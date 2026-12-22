#!/usr/bin/env python3
"""Render Stage A3 local demo/comparison videos from actual logs (no TTS, no paid API).

Videos:
  - a3_realtime_first_620s.mp4       : actual 30-min realtime run, first 620s (1 fps)
  - a3_realtime_casual_chat_10min.mp4: actual realtime run, 0-600s casual chat (1 fps)
  - a3_realtime_game_commentary_10min.mp4 : actual realtime run, 600-1200s game commentary (1 fps)
  - stageA_A2_A3_comparison_30s.mp4 : Stage A templates vs A2 actual realtime log vs A3 actual realtime game log
All rendered backgrounds are original mock content (PIL / a3_game_env / stage_a2 game_env). No OSS game footage.
"""
from __future__ import annotations
import argparse, json, math, sys
from pathlib import Path
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a3_game_env as G3
sys.path.insert(0, str(HERE.parents[1] / "stage_a2" / "scripts"))
import game_env as G2
sys.path.insert(0, str(HERE.parents[1] / "scripts"))
try:
    import simulate_stage_a as sim_a
except Exception:
    sim_a = None

W, H = 960, 540
FONT_PATH = None
for cand in [r"C:\Windows\Fonts\YuGothM.ttc", r"C:\Windows\Fonts\meiryo.ttc", r"C:\Windows\Fonts\msgothic.ttc",
             "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]:
    if Path(cand).exists(): FONT_PATH = cand; break


def font(size):
    try:
        return ImageFont.truetype(FONT_PATH, size) if FONT_PATH else ImageFont.load_default()
    except Exception:
        return ImageFont.load_default()


def load_jsonl(p):
    if not Path(p).exists(): return []
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def wrap_text(text, width):
    text = str(text or "")
    lines = []
    while len(text) > width:
        lines.append(text[:width]); text = text[width:]
    if text: lines.append(text)
    return lines[:2]


def make_casual_bg():
    img = Image.new("RGB", (W, H), (235, 240, 230)); d = ImageDraw.Draw(img)
    # warm sky gradient
    for y in range(0, 250):
        c = (int(168 + 50 * y / 250), int(205 + 30 * y / 250), int(232 + 12 * y / 250))
        d.line([(0, y), (W, y)], fill=c)
    # sun and clouds
    d.ellipse([760, 36, 840, 116], fill=(255, 236, 161)); d.ellipse([270, 50, 370, 90], fill=(250, 252, 255)); d.ellipse([310, 38, 410, 92], fill=(250, 252, 255))
    # distant hills
    d.polygon([(0, 260), (140, 190), (290, 250), (430, 170), (600, 250), (770, 195), (960, 260), (960, 330), (0, 330)], fill=(120, 170, 120))
    # engawa wooden veranda
    d.rectangle([0, 300, W, H], fill=(176, 128, 82))
    for k in range(8):
        d.line([(0, 320 + k * 30), (W, 320 + k * 30)], fill=(150, 104, 64), width=2)
    for k in range(13):
        d.line([(k * 80, 300), (k * 80 - 60, H)], fill=(160, 114, 72), width=1)
    # shoji sliding door
    d.rectangle([40, 100, 350, 370], fill=(245, 240, 220), outline=(90, 62, 40), width=6)
    for i in range(1, 4): d.line([(40 + i * 78, 100), (40 + i * 78, 370)], fill=(110, 80, 54), width=3)
    for j in range(1, 4): d.line([(40, 100 + j * 67), (350, 100 + j * 67)], fill=(110, 80, 54), width=3)
    # low table and tea set
    d.rectangle([560, 330, 870, 390], fill=(112, 78, 50), outline=(76, 52, 34), width=3)
    d.ellipse([680, 300, 760, 335], fill=(64, 92, 70)); d.rectangle([700, 286, 740, 300], fill=(64, 92, 70))
    d.ellipse([640, 326, 672, 342], fill=(235, 230, 214)); d.ellipse([780, 326, 812, 342], fill=(235, 230, 214))
    # plant
    d.rectangle([470, 360, 530, 430], fill=(146, 90, 58)); d.ellipse([455, 290, 510, 365], fill=(74, 142, 86)); d.ellipse([495, 315, 548, 380], fill=(92, 160, 100))
    return img


def draw_bubbles(img, bubbles, y0=86, max_bubbles=3):
    d = ImageDraw.Draw(img)
    f_small = font(17); f_text = font(19)
    y = y0
    for b in bubbles[-max_bubbles:]:
        sp = b.get("speaker", "A"); tx = b.get("text", "")
        if sp == "SILENCE" or b.get("turn_kind") == "silence":
            tx = "（沈黙）"
        emo = b.get("emotion") or ""
        kind = b.get("turn_kind") or b.get("kind") or ""
        tag = f"{sp}"
        if emo: tag += f" / {emo}"
        if kind: tag += f" / {kind}"
        if b.get("reply_to_user"): tag += " / ->USER"
        lines = wrap_text(tx, 29)
        bh = 42 + 24 * max(1, len(lines))
        if sp == "A": bg, outline = (242, 248, 255), (92, 120, 170)
        elif sp == "B": bg, outline = (255, 244, 228), (180, 120, 70)
        elif sp == "USER": bg, outline = (255, 252, 214), (170, 150, 50)
        else: bg, outline = (230, 230, 232), (120, 120, 120)
        d.rounded_rectangle([300, y, W - 14, y + bh], radius=12, fill=bg, outline=outline, width=2)
        d.text((314, y + 6), tag, font=f_small, fill=(120, 50, 40))
        ly = y + 27
        for ln in lines:
            d.text((314, ly), ln, font=f_text, fill=(22, 22, 28)); ly += 23
        y += bh + 8
        if y > H - 130: break
    return img


def draw_status(img, left, right=None):
    d = ImageDraw.Draw(img)
    f = font(15)
    d.rectangle([0, H - 28, W, H], fill=(16, 18, 24))
    d.text((12, H - 23), left, font=f, fill=(225, 230, 235))
    if right:
        tw = d.textlength(right, font=f)
        d.text((W - tw - 10, H - 23), right, font=f, fill=(180, 220, 180))
    return img


def make_rt_renderer(rt_rows, episode_events):
    displayed = [r for r in rt_rows if r.get("kind") == "displayed"]
    users = [r for r in rt_rows if r.get("kind") == "user_message"]
    percs = [r for r in rt_rows if r.get("kind") == "perception"]
    casual_bg = make_casual_bg()

    def active_bubbles(t):
        out = []
        for i, r in enumerate(displayed):
            t0 = float(r.get("t_wall", 0)); nxt = float(displayed[i + 1].get("t_wall", t0 + 9)) if i + 1 < len(displayed) else t0 + 9
            t1 = min(nxt, t0 + 9.0)
            if t0 <= t <= t1:
                out.append({"speaker": r.get("speaker"), "text": r.get("text", ""), "emotion": r.get("emotion"),
                            "turn_kind": r.get("turn_kind"), "reply_to_user": r.get("reply_to_user"), "t": t0})
        for u in users:
            t0 = float(u.get("t_wall", 0))
            if t0 <= t <= t0 + 6.0:
                out.append({"speaker": "USER", "text": u.get("text", ""), "emotion": None, "turn_kind": "user", "t": t0})
        out.sort(key=lambda b: b["t"])
        return out

    def render(t, frame_i):
        t = float(t)
        phase = "casual_chat" if t < 600.0 else "game_commentary"
        bubb = active_bubbles(t)
        if phase == "casual_chat":
            img = casual_bg.copy(); img = draw_bubbles(img, bubb, y0=92, max_bubbles=3)
            left = f"t={int(t)//60:02d}:{int(t)%60:02d} | casual chat | actual A3 realtime log (Qwen3-8B 4bit, wall-clock)"
            img = draw_status(img, left, "mock veranda")
        else:
            idx = max(0, min(len(episode_events) - 1, int((t - 600.0) // 20.0)))
            ev = episode_events[idx]
            img = G3.render_frame(ev, t, frame_i)  # HUD numbers only, no event code/desc
            img = draw_bubbles(img, bubb, y0=86, max_bubbles=3)
            latest_p = None
            for p in percs:
                if float(p.get("t_wall", 0)) <= t: latest_p = p
            perc_txt = ""
            if latest_p:
                pc = (latest_p.get("perceived") or {})
                perc_txt = f"pixel perception: {pc.get('event_guess', '?')} (change={pc.get('change_score', 0):.2f})"
            left = f"t={int(t)//60:02d}:{int(t)%60:02d} | game commentary | actual A3 realtime log | {perc_txt}"
            img = draw_status(img, left, "mock game")
        return img
    return render


def render_realtime_videos(rt_jsonl, out_dir, max_seconds=1200.0):
    rt_rows = load_jsonl(rt_jsonl)
    displayed = [r for r in rt_rows if r.get("kind") == "displayed"]
    observed = max([float(r.get("t_wall", 0)) for r in rt_rows if r.get("t_wall") is not None] + [0.0])
    if observed <= 1.0 and displayed:
        observed = max(float(r.get("t_wall", 0)) for r in displayed)
    _, _, _, evs = G3.make_episode("action", seed=7, n_events=90, duration=1800.0)
    render = make_rt_renderer(rt_rows, evs)
    paths = {
        "first620": out_dir / "a3_realtime_first_620s.mp4",
        "casual": out_dir / "a3_realtime_casual_chat_10min.mp4",
        "game": out_dir / "a3_realtime_game_commentary_10min.mp4",
    }
    vw_first = cv2.VideoWriter(str(paths["first620"]), cv2.VideoWriter_fourcc(*"mp4v"), 1.0, (W, H))
    vw_casual = cv2.VideoWriter(str(paths["casual"]), cv2.VideoWriter_fourcc(*"mp4v"), 1.0, (W, H))
    vw_game = cv2.VideoWriter(str(paths["game"]), cv2.VideoWriter_fourcc(*"mp4v"), 1.0, (W, H))
    end_t = int(min(max_seconds, max(620.0, observed)))
    written = {"first620": 0, "casual": 0, "game": 0}
    for t in range(0, end_t + 1):
        img = render(t, t)
        arr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        if t <= 620:
            vw_first.write(arr); written["first620"] += 1
        if t < 600:
            vw_casual.write(arr); written["casual"] += 1
        if 600 <= t < 1200:
            vw_game.write(arr); written["game"] += 1
    for vw in (vw_first, vw_casual, vw_game): vw.release()
    info = {
        "source_jsonl": str(rt_jsonl), "observed_wall_seconds": round(observed, 1), "fps": 1,
        "first620": {"path": str(paths["first620"]), "seconds": written["first620"], "note": "first 620s of actual realtime run (0-600 casual, 600-620 game)"},
        "casual": {"path": str(paths["casual"]), "seconds": written["casual"], "note": "0-600s casual chat section"},
        "game": {"path": str(paths["game"]), "seconds": written["game"], "note": "600-1200s game commentary section (clipped if observed shorter)"},
        "displayed_events_total": len(displayed), "perception_events": sum(1 for r in rt_rows if r.get("kind") == "perception"),
        "user_messages": sum(1 for r in rt_rows if r.get("kind") == "user_message"),
    }
    return info


def render_comparison(out_dir, rt_jsonl, a2_rt_jsonl, fps=5, seconds=30.0):
    ep = G2.make_episode("action", seed=3, duration=60.0, n_events=8)
    # Stage A template lines (authored banks; same reconstruction as A2 make_videos)
    if sim_a is not None:
        lines = [x for pool in sim_a.LINES.values() for x in pool]
    else:
        lines = ["いい感じだね！", "そうだね、次はどうする？", "うわ、すごい！", "落ち着いて行こう。"]
    bub_a = []
    for i, e in enumerate(ep.events):
        if e.t <= seconds:
            bub_a.append({"speaker": "A", "text": lines[(2 * i) % len(lines)], "emotion": "", "shown_at": e.t + 0.2})
            bub_a.append({"speaker": "B", "text": lines[(2 * i + 1) % len(lines)], "emotion": "", "shown_at": e.t + 0.8})
    # Stage A2 actual realtime log, first 30s
    a2_rows = load_jsonl(a2_rt_jsonl)
    bub_a2 = [{"speaker": r.get("speaker", "A"), "text": r.get("text", ""), "emotion": r.get("emotion", ""), "shown_at": float(r.get("t_release", 0))}
              for r in a2_rows if 0 <= float(r.get("t_release", 999)) <= seconds]
    # Stage A3 actual realtime game-phase log: 30s window from first game displayed event
    rt_rows = load_jsonl(rt_jsonl)
    game_dis = [r for r in rt_rows if r.get("kind") == "displayed" and r.get("phase") == "game_commentary"]
    if not game_dis:
        game_dis = [r for r in rt_rows if r.get("kind") == "displayed" and float(r.get("t_wall", 0)) >= 600.0]
    if game_dis:
        start = max(600.0, float(game_dis[0].get("t_wall", 600.0)) - 1.0)
        bub_a3 = [{"speaker": r.get("speaker", "A"), "text": r.get("text", ""), "emotion": r.get("emotion") or "", "shown_at": float(r.get("t_wall", 0)) - start}
                  for r in game_dis if start <= float(r.get("t_wall", 0)) <= start + seconds]
        a3_window = f"{start:.0f}-{start + seconds:.0f}s wall"
    else:
        bub_a3 = []
        a3_window = "no game-phase displayed events in downloaded log"
    path = out_dir / "stageA_A2_A3_comparison_30s.mp4"
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), float(fps), (1920, 1080))
    n_frames = int(seconds * fps)
    titles = [
        ("BEFORE: Stage A authored templates", "fixed alternating template bank (no LLM)"),
        ("AFTER: Stage A2 actual realtime log", "first 30s; neutral/250ms parser defaults; fixed A-first"),
        (f"AFTER: Stage A3 actual realtime game", f"{a3_window}"),
    ]
    for fi in range(n_frames):
        t = fi / float(fps)
        b1 = [b for b in bub_a if b["shown_at"] <= t < b["shown_at"] + 6.0]
        b2 = [b for b in bub_a2 if b["shown_at"] <= t < b["shown_at"] + 6.0]
        b3 = [b for b in bub_a3 if b["shown_at"] <= t < b["shown_at"] + 9.0]
        imgs = [G2.render_frame(ep, t, fi, b1), G2.render_frame(ep, t, fi, b2), G2.render_frame(ep, t, fi, b3)]
        canvas = Image.new("RGB", (1920, 1080), (12, 14, 20)); d = ImageDraw.Draw(canvas)
        for i, (im, (title, sub)) in enumerate(zip(imgs, titles)):
            x = i * 640
            panel = im.resize((640, 360))
            canvas.paste(panel, (x, 250))
            d.rectangle([x, 90, x + 640, 246], fill=(22, 26, 36))
            d.text((x + 14, 102), title, font=font(22), fill=(255, 220, 140) if i == 0 else ((170, 230, 255) if i == 1 else (160, 245, 190)))
            d.text((x + 14, 146), sub, font=font(16), fill=(225, 230, 235))
            # current line captions below panel
            cur = (b1, b2, b3)[i]
            cap = " / ".join(f"{b['speaker']}: {b['text'][:40]}" for b in cur[-2:]) if cur else "（発話待ち）"
            for k, ln in enumerate(wrap_text(cap, 42)):
                d.text((x + 14, 630 + k * 26), ln, font=font(18), fill=(240, 240, 240))
        d.text((20, 20), "Stage A / A2 / A3 comparison (30s) — illustrative original mock action scene; commentary lines from actual logs", font=font(26), fill=(245, 245, 245))
        d.text((20, 58), f"t={t:04.1f}s | A2: actual realtime first 30s (wall replay) | A3: actual realtime game-phase window | A3 lines: {len(bub_a3)} in window", font=font(17), fill=(190, 200, 210))
        vw.write(cv2.cvtColor(np.array(canvas), cv2.COLOR_RGB2BGR))
    vw.release()
    return {"path": str(path), "seconds": seconds, "fps": fps, "a3_lines": len(bub_a3), "a2_lines": len(bub_a2), "a3_window": a3_window}



def render_multigenre(out_dir, lookahead_jsonl, fps=2.0, sec_per_genre=5.0):
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    rows = load_jsonl(lookahead_jsonl)
    by_ctx = {}
    for r in rows:
        if r.get("scheme") == "F_variable":
            by_ctx[r.get("context_id")] = r.get("parsed") or []
    genres = ["action", "exploration", "puzzle", "strategy", "narrative", "unpredictable"]
    ctx_by_genre = {
        "action": "a3_c00040", "exploration": "a3_c00040", "puzzle": "a3_c00041",
        "strategy": "a3_c00042", "narrative": "a3_c00043", "unpredictable": "a3_c00044",
    }
    # pick unique contexts in order 40..44 plus 45 for action? Use 40-45 mapped to genres; actual rows exist for 40-47.
    ctx_by_genre = {"exploration": "a3_c00040", "puzzle": "a3_c00041", "strategy": "a3_c00042",
                    "narrative": "a3_c00043", "unpredictable": "a3_c00044", "action": "a3_c00045"}
    path = out_dir / "a3_multigenre_6genres_30s.mp4"
    n_total = int(len(genres) * sec_per_genre * fps)
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), float(fps), (W, H))
    eps = {g: G3.make_episode(g, seed=5, n_events=8, duration=60.0)[3] for g in genres}
    for fi in range(n_total):
        t_abs = fi / float(fps)
        gi = min(len(genres) - 1, int(t_abs // sec_per_genre))
        g = genres[gi]; t_local = t_abs - gi * sec_per_genre
        evs = eps[g]; eidx = min(len(evs) - 1, int(t_local * len(evs) / sec_per_genre))
        img = G3.render_frame(evs[eidx], t_abs, fi)
        cid = ctx_by_genre[g]
        lines = by_ctx.get(cid, [])
        active = []
        for j, e in enumerate(lines):
            t0 = 0.6 + j * 1.4
            if t0 <= t_local <= t0 + 2.2:
                active.append({"speaker": e.get("speaker", "A"), "text": e.get("text", ""), "emotion": e.get("emotion"),
                               "turn_kind": e.get("kind"), "reply_to_user": False})
        img = draw_bubbles(img, active, y0=86, max_bubbles=2)
        if not active and lines:
            img = draw_bubbles(img, [{"speaker": lines[-1].get("speaker", "A"), "text": lines[-1].get("text", ""),
                                      "emotion": lines[-1].get("emotion"), "turn_kind": lines[-1].get("kind")}], y0=86, max_bubbles=1)
        left = f"genre={g} (mock rendered by a3_game_env) | actual A3 lookahead F_variable lines ctx={cid} | t={t_abs:04.1f}s"
        img = draw_status(img, left, "pixel-pattern mock scene; not OSS/real game")
        vw.write(cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR))
    vw.release()
    return {"path": str(path), "seconds": len(genres) * sec_per_genre, "fps": fps, "genres": genres,
            "contexts": ctx_by_genre, "lines_source_scheme": "F_variable", "note": "6 original mock genres; actual A3 F_variable generation lines by context; illustrative pairing"}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results-dir", default=str(HERE.parent / "data" / "realtime"))
    ap.add_argument("--a2-realtime", default=str(HERE.parents[1] / "stage_a2" / "results" / "commentary_realtime.jsonl"))
    ap.add_argument("--out-dir", default=str(HERE.parent / "videos"))
    args = ap.parse_args()
    out = Path(args.out_dir); out.mkdir(parents=True, exist_ok=True)
    report = {}
    rt = Path(args.results_dir) / "realtime.jsonl"
    if rt.exists():
        report["realtime"] = render_realtime_videos(rt, out)
    report["comparison"] = render_comparison(out, rt, Path(args.a2_realtime))
    la = HERE.parent / "data" / "teacher_runs" / "lookahead.jsonl"
    if la.exists():
        report["multigenre"] = render_multigenre(out, la)
    for k, v in report.items():
        if isinstance(v, dict):
            for kk, vv in list(v.items()):
                if isinstance(vv, dict) and "path" in vv and Path(vv["path"]).exists():
                    vv["bytes"] = Path(vv["path"]).stat().st_size
        if "path" in v and Path(v["path"]).exists():
            v["bytes"] = Path(v["path"]).stat().st_size
    (out / "video_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("VIDEOS_A3_DONE", json.dumps({k: v.get("path") or list(v.keys()) for k, v in report.items()}, ensure_ascii=False))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Render local comparison/demo videos from A2 commentary logs using game_env (Japanese fonts)."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, str(Path(__file__).resolve().parent))
from game_env import make_episode, render_frame, write_episode_video, W, H, FONT_JA, FONT_MONO, _font


def load_jsonl(p):
    if not Path(p).exists(): return []
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()
    rd = Path(args.results_dir); out = Path(args.out_dir); out.mkdir(parents=True, exist_ok=True)
    report = {}
    # 1) after: virtual action sequential (first 60s) and lookahead_distilled_replan if available
    vrows = load_jsonl(rd / "commentary_virtual.jsonl")
    # reconstruct run episodes: virtual runs order was genres x schemes; compute run_index from summary if available
    vs = json.loads((rd / "commentary_virtual.summary.json").read_text(encoding="utf-8")) if (rd / "commentary_virtual.summary.json").exists() else None
    # We don't store run_idx in comments; use genre/scheme and seed by scanning summary order
    if vs:
        run_index = 0
        for run in vs.get("runs", []):
            genre, scheme = run["genre"], run["scheme"]
            seed = 3 + run_index
            run_index += 1
            if genre == "action" and scheme in ("sequential", "lookahead_distilled_replan"):
                cs = [c for c in vrows if c.get("genre") == genre and c.get("scheme") == scheme]
                # comments include virtual_minutes and show_time relative to 20-min episode; filter first 60s
                ep = make_episode(genre, seed=seed, duration=run["virtual_minutes"] * 60.0, n_events=run["n_events"])
                bub = [{"speaker": c["speaker"], "text": c["text"], "emotion": c.get("emotion", ""), "shown_at": c.get("show_time", 0)} for c in cs if c.get("show_time", 0) <= 75.0]
                # selection of displayed window done inside write_episode_video via window list: it filters by shown_at<=t<t+4
                fname = f"after_A2_{scheme}_action_60s.mp4"
                report[fname] = write_episode_video(ep, str(out / fname), fps=5, start=0.0, end=60.0, commentary=bub)
                # save comment sample
                (out / f"comments_{scheme}_action_60s.jsonl").write_text("\n".join(json.dumps({"shown_at": c.get("shown_at"), **{k: c.get(k) for k in ("speaker", "text", "emotion", "stance", "timing_ms")}}, ensure_ascii=False) for c in bub) + "\n", encoding="utf-8")
    # 2) before: stage A template lines
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
        import simulate_stage_a as sim
        lines = [x for pool in sim.LINES.values() for x in pool]
    except Exception:
        lines = ["いい感じだね！", "そうだね、次はどうする？", "うわ、すごい！", "落ち着いて行こう。"]
    ep_old = make_episode("action", seed=3, duration=120.0, n_events=8)
    bub_old = []
    for i, e in enumerate(ep_old.events):
        if e.t <= 56:
            bub_old.append({"speaker": "A", "text": lines[(2 * i) % len(lines)], "emotion": "", "shown_at": e.t + 0.2})
            bub_old.append({"speaker": "B", "text": lines[(2 * i + 1) % len(lines)], "emotion": "", "shown_at": e.t + 0.8})
    report["before_stageA_template_action_60s.mp4"] = write_episode_video(ep_old, str(out / "before_stageA_template_action_60s.mp4"), fps=5, start=0.0, end=60.0, commentary=bub_old)
    # 3) side-by-side 30s old vs new (image composition with labels)
    import cv2
    if vs:
        after_bub = None
        # find sequential action comments again
        cs = [c for c in vrows if c.get("genre") == "action" and c.get("scheme") == "sequential"]
        # reconstruct seed 3 (first run)
        ep_new = make_episode("action", seed=3, duration=vs["runs"][0]["virtual_minutes"] * 60.0, n_events=vs["runs"][0]["n_events"])
        after_bub = [{"speaker": c["speaker"], "text": c["text"], "emotion": c.get("emotion", ""), "shown_at": c.get("show_time", 0)} for c in cs if c.get("show_time", 0) <= 50]
        path = out / "compare_stageA_template_vs_A2_teacher_30s.mp4"
        fps = 5; n_frames = 30 * fps
        vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
        for i in range(n_frames):
            t = i / fps
            win_old = [b for b in bub_old if b["shown_at"] <= t < b["shown_at"] + 4.0]
            win_new = [b for b in after_bub if b["shown_at"] <= t < b["shown_at"] + 4.0]
            img_old = render_frame(ep_old, t, i, win_old)
            img_new = render_frame(ep_new, t, i, win_new)
            # side-by-side scaled to half each, plus labels on top? keep 960x540 total: two 480x270 panels with labels bars
            panel_w, panel_h = W // 2, H // 2
            canvas = Image.new("RGB", (W, H), (0, 0, 0))
            im_old = img_old.resize((panel_w, panel_h)); im_new = img_new.resize((panel_w, panel_h))
            canvas.paste(im_old, (0, 120)); canvas.paste(im_new, (panel_w, 120))
            d = ImageDraw.Draw(canvas)
            d.rectangle([0, 0, W, 110], fill=(20, 20, 26))
            d.text((20, 20), "BEFORE: Stage A authored templates (fixed lines)", font=_font(FONT_JA, 26), fill=(255, 190, 120))
            d.text((20, 62), "AFTER: A2 Qwen3-8B actual generated banter (sequential)", font=_font(FONT_JA, 26), fill=(150, 230, 200))
            d.text((20, H - 50), "Same mock action episode (original rendered content); old=template bank, new=teacher generation", font=_font(FONT_JA, 18), fill=(220, 220, 220))
            vw.write(cv2.cvtColor(np.array(canvas), cv2.COLOR_RGB2BGR))
        vw.release()
        report["compare_stageA_template_vs_A2_teacher_30s.mp4"] = {"path": str(path), "frames": n_frames, "fps": fps, "seconds": 30.0}
    # 4) 10-min+ continuous demo from realtime log (first 620s at 1fps) if exists
    rrows = load_jsonl(rd / "commentary_realtime.jsonl")
    rs = json.loads((rd / "commentary_realtime.summary.json").read_text(encoding="utf-8")) if (rd / "commentary_realtime.summary.json").exists() else None
    if rrows and rs:
        ep_rt = make_episode(rs.get("genre", "action"), seed=3, duration=rs.get("minutes", 30) * 60.0, n_events=rs.get("events_total", 225))
        bub_rt = [{"speaker": c.get("speaker", "A"), "text": c.get("text", ""), "emotion": c.get("emotion", ""), "shown_at": c.get("t_release", 0)}
                  for c in rrows if c.get("t_release", 0) <= 640]
        path = out / "commentary_10min_continuous_demo.mp4"
        report["commentary_10min_continuous_demo.mp4"] = write_episode_video(ep_rt, str(path), fps=1, start=0.0, end=620.0, commentary=bub_rt)
    # save report
    for k, v in report.items():
        p = Path(v["path"]) if isinstance(v, dict) and "path" in v else None
        if p and p.exists(): v["bytes"] = p.stat().st_size
    (out / "video_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("VIDEOS_DONE", json.dumps(report, ensure_ascii=False)[:1200])


if __name__ == "__main__":
    main()

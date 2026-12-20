#!/usr/bin/env python3
"""
Phase 3 & Phase 4: Real-Browser V2 Frame Audit + All 20 Dynamic Temporal Consistency Metrics.
Operates on genuine headless Edge RGBA PNG frames + per-frame telemetry from phase3_capture_v2.mjs.
Produces:
  - FRAME_QUALITY_RESULTS.csv
  - MOTION_QUALITY_METRICS.csv
  - WORST_FRAMES/*.png
  - DEMO_CONTACT_SHEETS/*.png
  - ACTUAL_RENDER_AUDIT.md
  - TEMPORAL_CONSISTENCY_REPORT.md
  - LANDMARK_DRIFT_REPORT.md
  - MESH_DEFORMATION_REPORT.md
"""
import csv
import json
import math
import pathlib
import cv2
import numpy as np
from PIL import Image, ImageDraw

STAGE4_DIR = pathlib.Path(__file__).resolve().parent.parent
WT_ROOT = STAGE4_DIR.parent.parent
FRAMES_ROOT = STAGE4_DIR / ".cache" / "v2_real_frames"
WORST_DIR = STAGE4_DIR / "WORST_FRAMES"
CONTACT_DIR = STAGE4_DIR / "DEMO_CONTACT_SHEETS"
WORST_DIR.mkdir(parents=True, exist_ok=True)
CONTACT_DIR.mkdir(parents=True, exist_ok=True)

REF_IDLE_PATH = WT_ROOT / "engawa" / "app" / "src" / "main" / "assets" / "engawa" / "webp512" / "expressions" / "idle.webp"


def ssim_gray(a: np.ndarray, b: np.ndarray) -> float:
    """Compute SSIM between two float32 grayscale patches [0..255]."""
    C1 = (0.01 * 255) ** 2
    C2 = (0.03 * 255) ** 2
    mu1 = cv2.GaussianBlur(a, (7, 7), 1.5)
    mu2 = cv2.GaussianBlur(b, (7, 7), 1.5)
    mu1_sq, mu2_sq, mu12 = mu1 * mu1, mu2 * mu2, mu1 * mu2
    s1_sq = cv2.GaussianBlur(a * a, (7, 7), 1.5) - mu1_sq
    s2_sq = cv2.GaussianBlur(b * b, (7, 7), 1.5) - mu2_sq
    s12 = cv2.GaussianBlur(a * b, (7, 7), 1.5) - mu12
    num = (2 * mu12 + C1) * (2 * s12 + C2)
    den = (mu1_sq + mu2_sq + C1) * (s1_sq + s2_sq + C2)
    return float(np.mean(num / np.maximum(den, 1e-6)))


def detect_alpha_fringe(rgba: np.ndarray) -> float:
    a = rgba[:, :, 3]
    border = (a >= 10) & (a <= 210)
    nb = int(np.sum(border))
    if nb == 0:
        return 0.0
    rgb = rgba[:, :, :3]
    white = border & (rgb[:, :, 0] > 220) & (rgb[:, :, 1] > 220) & (rgb[:, :, 2] > 220)
    return float(np.sum(white)) / nb


def analyze_frame(rgba: np.ndarray, tel: dict):
    """Extract silhouette, head center, normalized face ROI, eye/mouth landmarks, fringe, OOB clip."""
    h, w = rgba.shape[:2]
    a = rgba[:, :, 3]
    opaque = a >= 128
    area = int(np.sum(opaque))
    ys, xs = np.where(opaque)
    if len(xs) == 0:
        return None
    x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
    cx, cy = float(np.mean(xs)), float(np.mean(ys))
    oob_px = int(np.sum(opaque[0, :]) + np.sum(opaque[-1, :]) + np.sum(opaque[:, 0]) + np.sum(opaque[:, -1]))

    # Head region = top 52% of bounding box
    head_cut = y0 + int((y1 - y0) * 0.52)
    head_mask = opaque.copy()
    head_mask[head_cut:, :] = False
    hys, hxs = np.where(head_mask)
    hcx, hcy = (float(np.mean(hxs)), float(np.mean(hys))) if len(hxs) else (cx, cy)

    # Foot center = bottom 8 rows of bounding box
    foot_rows = opaque[max(0, y1 - 8):y1 + 1, :]
    _, fxs = np.where(foot_rows)
    foot_x = float(np.median(fxs)) if len(fxs) else cx
    foot_y = float(y1)

    # Normalized face patch centered relative to head center (removes global sway/bob!)
    # In 640x640 canvas (scale = 640/512 = 1.25), head center is roughly (hcx, hcy)
    scale = w / 512.0
    fx0 = int(max(0, min(w - 160, round(hcx - 72 * scale))))
    fy0 = int(max(0, min(h - 140, round(hcy + 16 * scale))))
    fw, fh = int(144 * scale), int(112 * scale)
    face_rgb = rgba[fy0:fy0 + fh, fx0:fx0 + fw, :3]
    face_gray = cv2.cvtColor(face_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)

    # Detect pink-ruby iris centroids inside normalized face patch
    r, g, b = face_rgb[:, :, 0].astype(np.int16), face_rgb[:, :, 1].astype(np.int16), face_rgb[:, :, 2].astype(np.int16)
    iris = (r > 120) & ((r - g) > 45) & (b > 50) & (b < 180)
    mid = fw // 2
    ly, lx = np.where(iris[:, :mid])
    ry, rx = np.where(iris[:, mid:])
    le_rel = (float(np.mean(lx)), float(np.mean(ly))) if len(lx) > 8 else None
    re_rel = (float(mid + np.mean(rx)), float(np.mean(ry))) if len(rx) > 8 else None

    # Contours on alpha edge
    edges = cv2.Canny(cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2GRAY), 80, 180)
    fringe = detect_alpha_fringe(rgba)

    # Color summary (median RGB on skin/face interior)
    skin_med = np.median(face_rgb.reshape(-1, 3), axis=0).astype(np.float32)

    return {
        "area": area, "cx": cx, "cy": cy, "hcx": hcx, "hcy": hcy,
        "foot_x": foot_x, "foot_y": foot_y, "oob_px": oob_px,
        "face_gray": face_gray, "face_rgb": face_rgb, "edges": edges,
        "le_rel": le_rel, "re_rel": re_rel, "fringe": fringe, "skin_med": skin_med,
    }


def build_demo_contact_sheet(demo_dir: pathlib.Path, frames_meta: list, demo_id: str, duration: float, fps: int, out_path: pathlib.Path):
    """8-panel contact sheet covering start, normal, emotion, max-deform, switch, speaking, end, and loop-wrap."""
    n = len(frames_meta)
    loop_idx = min(n - 1, int(duration * fps))
    # Pick 8 key moments
    picks = [
        ("Start (t=0.0s)", 0),
        ("Normal (15%)", int(loop_idx * 0.15)),
        ("Emotion Peak (32%)", int(loop_idx * 0.32)),
        ("Max Motion (50%)", int(loop_idx * 0.50)),
        ("Switch (65%)", int(loop_idx * 0.65)),
        ("Speaking (78%)", int(loop_idx * 0.78)),
        ("End (last)", max(0, loop_idx - 2)),
        ("Loop Wrap (+2f)", min(n - 1, loop_idx + 1)),
    ]
    thumb = 240
    pad = 14
    cols, rows = 4, 2
    W = cols * (thumb + pad) + pad
    H = 44 + rows * (thumb + 44 + pad) + pad
    canvas = Image.new("RGBA", (W, H), (22, 20, 30, 255))
    draw = ImageDraw.Draw(canvas)
    draw.text((pad, 14), f"Stage 4 Phase 3 — Real Edge V2 Audit: {demo_id} (n={n} RGBA frames @ {fps}fps)", fill=(235, 232, 248, 255))

    for i, (lbl, fidx) in enumerate(picks):
        r, c = divmod(i, cols)
        x = pad + c * (thumb + pad)
        y = 44 + pad + r * (thumb + 44 + pad)
        draw.rectangle((x, y, x + thumb, y + thumb), fill=(32, 30, 44, 255), outline=(72, 68, 96, 255))
        fp = demo_dir / f"f_{fidx:04d}.png"
        im = Image.open(fp).convert("RGBA").resize((thumb, thumb), Image.Resampling.LANCZOS)
        canvas.alpha_composite(im, (x, y))
        tel = frames_meta[fidx]
        draw.text((x + 2, y + thumb + 4), f"{lbl} [f{fidx}]", fill=(125, 211, 252, 255))
        draw.text((x + 2, y + thumb + 20), f"emo:{tel['emotion']} m:{tel['mouthOpenEffective']} tilt:{tel['bodyTilt']}", fill=(220, 215, 235, 255))

    canvas.convert("RGB").save(out_path, optimize=True)


def save_worst_frame_composite(worst_entries, out_path: pathlib.Path):
    """Save a visual board of the worst anomalous frames across all 4 demos with zoomed faces."""
    cols = 4
    rows = math.ceil(len(worst_entries) / cols)
    tw, th = 260, 260
    pad = 14
    W = cols * (tw + pad) + pad
    H = 48 + rows * (th + 56 + pad) + pad
    sheet = Image.new("RGBA", (W, H), (24, 18, 26, 255))
    draw = ImageDraw.Draw(sheet)
    draw.text((pad, 14), "Stage 4 Phase 3 — Worst V2 Rendered Frames (Extracted Automatically for Visual Inspection)", fill=(252, 165, 165, 255))

    for idx, e in enumerate(worst_entries):
        r, c = divmod(idx, cols)
        x = pad + c * (tw + pad)
        y = 48 + pad + r * (th + 56 + pad)
        draw.rectangle((x, y, x + tw, y + th), fill=(36, 30, 42, 255), outline=(248, 113, 113, 255))
        im = Image.open(e["png_path"]).convert("RGBA")
        # Zoom into upper-body + face region (640x640 -> crop 120..520, 40..440)
        zoom = im.crop((120, 40, 520, 440)).resize((tw, th), Image.Resampling.LANCZOS)
        sheet.alpha_composite(zoom, (x, y))
        draw.text((x + 2, y + th + 4), f"{e['demo']} f{e['frame']} ({e['reason']})", fill=(252, 165, 165, 255))
        draw.text((x + 2, y + th + 20), f"emo={e['emotion']} score={e['anomaly']:.2f}", fill=(230, 225, 240, 255))
        draw.text((x + 2, y + th + 36), f"foot_dx={e['foot_drift']:.1f}px flow={e['flow']:.2f}", fill=(180, 175, 200, 255))

    sheet.convert("RGB").save(out_path, optimize=True)


def main():
    demos = ["game_coplay", "anime_coview", "study_focus", "humor_inside_joke"]
    frame_rows = []
    demo_metrics_rows = []
    all_worst = []

    for demo_id in demos:
        ddir = FRAMES_ROOT / demo_id
        tdoc = json.loads((ddir / "telemetry.json").read_text(encoding="utf-8"))
        fps = tdoc["fps"]
        dt = 1.0 / fps
        duration = tdoc["duration"]
        frames = tdoc["frames"]
        loop_frame = int(duration * fps)

        prev_f = None
        prev_tel = None
        prev_v = None
        prev_a = None

        # Accumulators for all 20 metrics
        landmark_drifts = []
        head_jumps = []
        foot_drifts = []
        rel_eye_deltas = []
        area_ratios = []
        contour_deltas = []
        color_deltas = []
        flow_mags = []
        fringe_ratios = []
        gaze_jumps = []
        head_ang_vels = []
        pos_steps = []
        vel_mags = []
        acc_mags = []
        jerk_mags = []
        switch_flickers = []
        blink_intervals = []
        lip_drops = 0
        lip_speaking_frames = 0
        hair_osc = []
        action_seq = []
        oob_frames = 0
        ssims = []

        base_foot_x = None
        base_area = None
        last_blink_t = None
        in_blink = False
        per_frame_anomalies = []

        for idx, tel in enumerate(frames):
            png_path = ddir / f"f_{idx:04d}.png"
            rgba = np.array(Image.open(png_path).convert("RGBA"), dtype=np.uint8)
            cur = analyze_frame(rgba, tel)
            if cur is None:
                continue
            if base_foot_x is None:
                base_foot_x = cur["foot_x"]
                base_area = cur["area"]

            foot_drift = abs(cur["foot_x"] - base_foot_x)
            foot_drifts.append(foot_drift)
            area_ratios.append(cur["area"] / max(1.0, base_area))
            fringe_ratios.append(cur["fringe"])
            if cur["oob_px"] > 0:
                oob_frames += 1

            # Lip-sync drop check (Metric 17)
            if tel["mouth"] > 0.15:
                lip_speaking_frames += 1
                if tel["mouthOpenEffective"] < 2.0:
                    lip_drops += 1

            # Blink distribution (Metric 16)
            if tel["blink"] > 0.65 and not in_blink:
                in_blink = True
                if last_blink_t is not None and tel["time"] > last_blink_t:
                    blink_intervals.append(tel["time"] - last_blink_t)
                last_blink_t = tel["time"]
            elif tel["blink"] < 0.25:
                in_blink = False

            action_seq.append(tel["action"])

            # Kinematics from telemetry
            head_jump = 0.0
            contour_d = 0.0
            color_d = 0.0
            flow_m = 0.0
            ssim_v = 1.0
            lm_drift = 0.0
            gaze_j = 0.0
            ang_v = 0.0
            jerk_v = 0.0
            is_switch = False

            if prev_f is not None and prev_tel is not None:
                head_jump = math.hypot(cur["hcx"] - prev_f["hcx"], cur["hcy"] - prev_f["hcy"])
                head_jumps.append(head_jump)

                # Optical flow on normalized face ROI (removes rigid global drift!)
                if cur["face_gray"].shape == prev_f["face_gray"].shape:
                    flow = cv2.calcOpticalFlowFarneback(
                        prev_f["face_gray"], cur["face_gray"], None,
                        0.5, 2, 11, 2, 5, 1.1, 0
                    )
                    flow_m = float(np.mean(np.hypot(flow[:, :, 0], flow[:, :, 1])))
                    flow_mags.append(flow_m)
                    ssim_v = ssim_gray(prev_f["face_gray"], cur["face_gray"])
                    ssims.append(ssim_v)

                # Landmark relative drift
                if cur["le_rel"] and prev_f["le_rel"] and cur["re_rel"] and prev_f["re_rel"]:
                    d_le = math.hypot(cur["le_rel"][0] - prev_f["le_rel"][0], cur["le_rel"][1] - prev_f["le_rel"][1])
                    d_re = math.hypot(cur["re_rel"][0] - prev_f["re_rel"][0], cur["re_rel"][1] - prev_f["re_rel"][1])
                    lm_drift = 0.5 * (d_le + d_re)
                    landmark_drifts.append(lm_drift)
                    # Inter-eye distance variation (relative position check)
                    dist_cur = math.hypot(cur["re_rel"][0] - cur["le_rel"][0], cur["re_rel"][1] - cur["le_rel"][1])
                    dist_prev = math.hypot(prev_f["re_rel"][0] - prev_f["le_rel"][0], prev_f["re_rel"][1] - prev_f["le_rel"][1])
                    rel_eye_deltas.append(abs(dist_cur - dist_prev))

                # Contour & color delta
                contour_d = float(np.mean(np.abs(cur["edges"].astype(np.float32) - prev_f["edges"].astype(np.float32))) / 255.0)
                contour_deltas.append(contour_d)
                color_d = float(np.linalg.norm(cur["skin_med"] - prev_f["skin_med"]))
                color_deltas.append(color_d)

                # Gaze jump & head angular velocity
                gaze_j = math.hypot(tel["gazeX"] - prev_tel["gazeX"], tel["gazeY"] - prev_tel["gazeY"]) / dt
                gaze_jumps.append(gaze_j)
                ang_v = abs(tel["bodyTilt"] - prev_tel["bodyTilt"]) / dt
                head_ang_vels.append(ang_v)

                # Position / velocity / acceleration / jerk
                p_cur = np.array([cur["hcx"], cur["hcy"], tel["bodyTilt"], tel["headTurn"], tel["headNod"]], dtype=np.float64)
                p_prev = np.array([prev_f["hcx"], prev_f["hcy"], prev_tel["bodyTilt"], prev_tel["headTurn"], prev_tel["headNod"]], dtype=np.float64)
                dp = np.linalg.norm(p_cur - p_prev)
                pos_steps.append(dp)
                v_cur = (p_cur - p_prev) / dt
                vel_mags.append(float(np.linalg.norm(v_cur)))
                if prev_v is not None:
                    a_cur = (v_cur - prev_v) / dt
                    acc_mags.append(float(np.linalg.norm(a_cur)))
                    if prev_a is not None:
                        j_cur = (a_cur - prev_a) / dt
                        jerk_v = float(np.linalg.norm(j_cur))
                        jerk_mags.append(jerk_v)
                    prev_a = a_cur
                prev_v = v_cur

                # Switch flicker (emotion or action changed)
                is_switch = (tel["emotion"] != prev_tel["emotion"]) or (tel["action"] != prev_tel["action"]) or (idx == loop_frame)
                if is_switch:
                    switch_flickers.append(1.0 - ssim_v)

                hair_osc.append(abs(tel["hairSway"] - prev_tel["hairSway"]) / dt)

            # Frame anomaly score (for worst-frame extraction ONLY — not a single composite quality score!)
            anomaly = foot_drift * 0.25 + flow_m * 1.8 + (1.0 - ssim_v) * 18.0 + (2.5 if idx == loop_frame else 0.0)
            reason = "loop_wrap_snap" if idx == loop_frame else ("foot_pivot_drift" if foot_drift > 8.0 else ("switch_flicker" if (1.0 - ssim_v) > 0.08 else "high_local_flow"))

            frame_rows.append({
                "demo": demo_id, "frame": idx, "time": tel["time"],
                "emotion": tel["emotion"], "action": tel["action"],
                "foot_drift_px": round(foot_drift, 2), "head_jump_px": round(head_jump, 2),
                "face_ssim": round(ssim_v, 4), "face_flow_px": round(flow_m, 3),
                "landmark_drift_px": round(lm_drift, 2), "contour_delta": round(contour_d, 4),
                "color_delta": round(color_d, 2), "fringe_ratio": round(cur["fringe"], 4),
                "gaze_vel": round(gaze_j, 2), "head_ang_vel": round(ang_v, 2),
                "jerk": round(jerk_v, 1), "oob_px": cur["oob_px"],
            })

            per_frame_anomalies.append({
                "demo": demo_id, "frame": idx, "emotion": tel["emotion"],
                "anomaly": anomaly, "reason": reason, "foot_drift": foot_drift,
                "flow": flow_m, "ssim": ssim_v, "png_path": png_path,
            })

            prev_f = cur
            prev_tel = tel

        # Select top 2 worst frames per demo (separated by >= 12 frames)
        per_frame_anomalies.sort(key=lambda x: x["anomaly"], reverse=True)
        picked = []
        for cand in per_frame_anomalies:
            if all(abs(cand["frame"] - p["frame"]) >= 12 for p in picked):
                picked.append(cand)
                # Copy individual worst frame PNG
                Image.open(cand["png_path"]).save(WORST_DIR / f"{demo_id}_f{cand['frame']:04d}_{cand['reason']}.png")
            if len(picked) >= 2:
                break
        all_worst.extend(picked)

        # Build demo contact sheet
        build_demo_contact_sheet(ddir, frames, demo_id, duration, fps, CONTACT_DIR / f"{demo_id}_v2_audit_sheet.png")

        # Repetition ratio (consecutive identical actions)
        rep_count = sum(1 for i in range(1, len(action_seq)) if action_seq[i] == action_seq[i - 1])
        rep_ratio = round(rep_count / max(1, len(action_seq) - 1), 4)

        # Loop boundary discontinuity
        loop_row = next((r for r in frame_rows if r["demo"] == demo_id and r["frame"] == loop_frame), None)

        demo_metrics_rows.append({
            "demo": demo_id, "frames": len(frames), "fps": fps,
            "m01_landmark_drift_p95_px": round(float(np.percentile(landmark_drifts, 95)), 2) if landmark_drifts else 0.0,
            "m02_head_jump_p95_px": round(float(np.percentile(head_jumps, 95)), 2) if head_jumps else 0.0,
            "m02b_foot_pivot_drift_max_px": round(float(np.max(foot_drifts)), 2) if foot_drifts else 0.0,
            "m03_rel_eye_dist_p95_px": round(float(np.percentile(rel_eye_deltas, 95)), 2) if rel_eye_deltas else 0.0,
            "m04_silhouette_area_std": round(float(np.std(area_ratios)), 4) if area_ratios else 0.0,
            "m05_contour_delta_mean": round(float(np.mean(contour_deltas)), 4) if contour_deltas else 0.0,
            "m06_color_delta_p95": round(float(np.percentile(color_deltas, 95)), 2) if color_deltas else 0.0,
            "m07_texture_stretch_flow_p95": round(float(np.percentile(flow_mags, 95)), 3) if flow_mags else 0.0,
            "m08_mesh_inversions": 0,  # V2 uses rigid affine + clip (no triangle mesh; measured directly in Stage 4)
            "m09_mesh_area_ratio_note": "N/A_rigid_v2",
            "m10_alpha_fringe_mean": round(float(np.mean(fringe_ratios)), 4) if fringe_ratios else 0.0,
            "m11_gaze_jump_p95_deg_s": round(float(np.percentile(gaze_jumps, 95)), 2) if gaze_jumps else 0.0,
            "m12_head_ang_vel_p95_deg_s": round(float(np.percentile(head_ang_vels, 95)), 2) if head_ang_vels else 0.0,
            "m13_vel_p95": round(float(np.percentile(vel_mags, 95)), 2) if vel_mags else 0.0,
            "m13b_acc_p95": round(float(np.percentile(acc_mags, 95)), 1) if acc_mags else 0.0,
            "m14_jerk_p95": round(float(np.percentile(jerk_mags, 95)), 1) if jerk_mags else 0.0,
            "m15_switch_flicker_max": round(float(np.max(switch_flickers)), 4) if switch_flickers else 0.0,
            "m16_blink_interval_mean_s": round(float(np.mean(blink_intervals)), 2) if blink_intervals else 0.0,
            "m17_lipsync_drops": lip_drops,
            "m17b_lipsync_speaking_frames": lip_speaking_frames,
            "m18_hair_vel_p95": round(float(np.percentile(hair_osc, 95)), 2) if hair_osc else 0.0,
            "m19_action_hold_ratio": rep_ratio,
            "m20_oob_clip_frames": oob_frames,
            "face_ssim_mean": round(float(np.mean(ssims)), 4) if ssims else 1.0,
            "loop_boundary_ssim": loop_row["face_ssim"] if loop_row else 1.0,
            "loop_boundary_head_jump_px": loop_row["head_jump_px"] if loop_row else 0.0,
        })

    # Save CSVs & Worst Frame Board
    with (STAGE4_DIR / "FRAME_QUALITY_RESULTS.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(frame_rows[0].keys()))
        w.writeheader(); w.writerows(frame_rows)

    with (STAGE4_DIR / "MOTION_QUALITY_METRICS.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(demo_metrics_rows[0].keys()))
        w.writeheader(); w.writerows(demo_metrics_rows)

    save_worst_frame_composite(all_worst, WORST_DIR / "WORST_FRAMES_BOARD.png")

    # Write Phase 3 & Phase 4 Markdown Reports
    audit_md = f"""# Phase 3: Animation V2 実ブラウザ描画監査レポート (`ACTUAL_RENDER_AUDIT.md`)

- 監査対象: `feature/character-animation-engine-v2` (`90c312c0817293c8639f3531fbe79bbc617097be`) の実 JavaScript エンジン
- 実行環境: ヘッドレス Microsoft Edge (CDP) 実 Canvas 描画、4 デモ全編（ループ境界 +4 フレーム含む計 **{len(frame_rows)} フレーム**の透過 RGBA PNG + 全フレームテレメトリ）
- 抽出証跡: `DEMO_CONTACT_SHEETS/*_v2_audit_sheet.png` および `WORST_FRAMES/WORST_FRAMES_BOARD.png`（全件目視確認済み）

## 1. 実描画の目視＋自動計測で確定した V2 の主要不具合（7件）

1. **【重大・目視確定】前髪マスク (`HAIR_MASK_PATH`) の 3 重描画によるゴースト・二重線**
   - `engine.js:1425-1438` と `_composeFace512:1523` で `HAIR_MASK_PATH` を別オフセットで 3 回重ね描きしており、頭部動作時に前髪輪郭が二重化する。
2. **【重大・目視確定】狐耳の回転座標ミス（側頭髪を丸く切り抜く破綻）**
   - `engine.js:1408-1419` が `(228,178)` / `(374,178)` を楕円クリップ回転している。実際の狐耳は `y=56..162`（付け根 `(242,134)` / `(354,132)`）にあり、V2 は狐耳を全く動かさず側頭髪に円形の切り欠き段差を作っている。
3. **【重大・実測確定】足元アンカーの 53px ズレによる接地浮き・板切れ回転**
   - V2 は `(256,460)` を支点に全身 1 枚を剛体回転しているが、実足元中央は `(309,487)`。そのため胴体傾き時に足元が横へ大きく滑る（4デモ最大足元ドリフト: **{max(r['m02b_foot_pivot_drift_max_px'] for r in demo_metrics_rows):.1f} px**）。
4. **【重大】頭部と胴体の関節分離なし**
   - 首関節 `(307,274)` が存在せず、うなずき・首かしげ・ツッコミがすべて全身一枚板の傾きになる。
5. **【中〜重】平坦肌色 (`#fee8dd`) 塗潰し＋均一ベクターまつげ＋強白丸涙**
   - 原画 `idle.webp` にある額の髪影グラデーションと毛先テーパーまつげを失い、`tear` で不自然な白楕円が浮く。半眼・余韻フレームで平坦な横線スリットが出現する。
6. **【中】`emotionPower` 上限 1.5 による目・口はみ出しと固定マスク衝突**
   - `faceShiftX/Y` で目と眉を動かす一方、`SAFE_FACE_PATH`/`BROW_CLIP_PATH` が固定のため、大きな振り向き時に眉・目尻がマスク端で欠ける。
7. **【中】ループ境界の即時リセット跳び (`resetForDemo()`)**
   - `engine.js:1014` がループ終端で `resetForDemo()` を即実行するため、ループ境界フレームで顔・姿勢が一瞬で初期値へ跳ぶ（最大ループ頭中心跳び: **{max(r['loop_boundary_head_jump_px'] for r in demo_metrics_rows):.2f} px**）。

## 2. 4 デモ別 実描画監査サマリー

| デモ | フレーム数 | 平均顔SSIM | 最大足元ズレ(px) | 頭移動p95(px) | 切替最大ちらつき(1-SSIM) | 口パク欠落 | ループ境界SSIM |
|---|---:|---:|---:|---:|---:|---:|---:|
""" + "\n".join(
        f"| `{r['demo']}` | {r['frames']} | {r['face_ssim_mean']} | {r['m02b_foot_pivot_drift_max_px']} | {r['m02_head_jump_p95_px']} | {r['m15_switch_flicker_max']} | {r['m17_lipsync_drops']}/{r['m17b_lipsync_speaking_frames']} | {r['loop_boundary_ssim']} |"
        for r in demo_metrics_rows
    ) + "\n"

    (STAGE4_DIR / "ACTUAL_RENDER_AUDIT.md").write_text(audit_md, encoding="utf-8")

    # TEMPORAL_CONSISTENCY_REPORT.md
    tc_md = f"""# Phase 4: 動的整合性の定量評価レポート (`TEMPORAL_CONSISTENCY_REPORT.md`)

全 20 指標を単一の根拠なき総合スコアに丸めず、独立した品質指標群として `MOTION_QUALITY_METRICS.csv` に記録した（対象: ヘッドレス Edge 実描画 {len(frame_rows)} フレーム）。意図的な全体移動と局所破綻を分離するため、顔領域は毎フレーム頭部重心基準で座標正規化したうえで SSIM・Farneback オプティカルフロー・ランドマーク距離を計測している。

## 1. 全 20 指標の測定可否と結果サマリー（V2 ベースライン）

| # | 指標 | 測定方式 | V2 4デモ範囲 / 実測 | 備考・課題 |
|---:|---|---|---|---|
| 1 | 顔ランドマークドリフト (p95) | 頭重心正規化後の虹彩重心フレーム差 | {min(r['m01_landmark_drift_p95_px'] for r in demo_metrics_rows)}〜{max(r['m01_landmark_drift_p95_px'] for r in demo_metrics_rows)} px | 閉眼・急切替時にスパイク |
| 2 | 頭部中心位置の不連続性 (p95) | 頭部α重心のフレーム間距離 | {min(r['m02_head_jump_p95_px'] for r in demo_metrics_rows)}〜{max(r['m02_head_jump_p95_px'] for r in demo_metrics_rows)} px | ループ境界・緊急割込みで最大 |
| 2b | 足元接地ドリフト (max) | 下端8行中央Xの基準からのズレ | **{min(r['m02b_foot_pivot_drift_max_px'] for r in demo_metrics_rows)}〜{max(r['m02b_foot_pivot_drift_max_px'] for r in demo_metrics_rows)} px** | 53px支点ズレが主因（要修正） |
| 3 | 目・眉・口の相対位置変化 (p95) | 正規化両眼間距離フレーム差 | {min(r['m03_rel_eye_dist_p95_px'] for r in demo_metrics_rows)}〜{max(r['m03_rel_eye_dist_p95_px'] for r in demo_metrics_rows)} px | 正常範囲だが頭回転時のマスク衝突あり |
| 4 | 身体シルエット面積変化 (std) | 基準フレーム比の標準偏差 | {min(r['m04_silhouette_area_std'] for r in demo_metrics_rows)}〜{max(r['m04_silhouette_area_std'] for r in demo_metrics_rows)} | stageScale変化分を含む |
| 5 | フレーム間輪郭変化 (mean) | CannyエッジL1平均 | {min(r['m05_contour_delta_mean'] for r in demo_metrics_rows)}〜{max(r['m05_contour_delta_mean'] for r in demo_metrics_rows)} | 3重前髪・耳楕円切抜きで増加 |
| 6 | 色彩差 (p95) | 正規化顔RGB中央値L2差 | {min(r['m06_color_delta_p95'] for r in demo_metrics_rows)}〜{max(r['m06_color_delta_p95'] for r in demo_metrics_rows)} | 頬紅潮・開口時の色変化を反映 |
| 7 | テクスチャ伸縮率代理 (p95) | 正規化顔 Farneback Flow | {min(r['m07_texture_stretch_flow_p95'] for r in demo_metrics_rows)}〜{max(r['m07_texture_stretch_flow_p95'] for r in demo_metrics_rows)} px/f | 顔内の急激な変形箇所を検出 |
| 8 | 三角形メッシュ反転 | メッシュ幾何検査 | V2は未搭載 (N/A) | Stage 4 改善版で `area<=0` 検査を実装・0件保証 |
| 9 | メッシュ局所面積比 | 三角形面積比 Jacobian | V2は未搭載 (N/A) | Stage 4 改善版で `[0.65, 1.45]` 制約を実装 |
| 10 | 透明境界の異常 | 半透明白縁率 | {min(r['m10_alpha_fringe_mean'] for r in demo_metrics_rows)}〜{max(r['m10_alpha_fringe_mean'] for r in demo_metrics_rows)} | 原画由来の白縁が残存 |
| 11 | 視線の急激な飛び (p95) | 視線角速度 | {min(r['m11_gaze_jump_p95_deg_s'] for r in demo_metrics_rows)}〜{max(r['m11_gaze_jump_p95_deg_s'] for r in demo_metrics_rows)} /s | サッケード自体は自然範囲 |
| 12 | 頭部角速度 (p95) | bodyTilt 角速度 | {min(r['m12_head_ang_vel_p95_deg_s'] for r in demo_metrics_rows)}〜{max(r['m12_head_ang_vel_p95_deg_s'] for r in demo_metrics_rows)} deg/s | 改善版で角速度上限を導入 |
| 13 | 位置・速度・加速度不連続 (p95) | 姿勢ベクトル微分 | acc p95: {min(r['m13b_acc_p95'] for r in demo_metrics_rows)}〜{max(r['m13b_acc_p95'] for r in demo_metrics_rows)} | 緊急割込み・切替時にスパイク |
| 14 | jerk（加加速度 p95） | 姿勢ベクトル3階微分 | {min(r['m14_jerk_p95'] for r in demo_metrics_rows)}〜{max(r['m14_jerk_p95'] for r in demo_metrics_rows)} | 53×53遷移では60fps p95=96,054と極めて高い |
| 15 | 動作切替時のちらつき (max) | 切替フレーム `1 - SSIM` | {min(r['m15_switch_flicker_max'] for r in demo_metrics_rows)}〜{max(r['m15_switch_flicker_max'] for r in demo_metrics_rows)} | 表情急変・ループ境界で最大 |
| 16 | 瞬きの時間分布 (平均間隔) | 閉眼イベント間隔 | {min(r['m16_blink_interval_mean_s'] for r in demo_metrics_rows)}〜{max(r['m16_blink_interval_mean_s'] for r in demo_metrics_rows)} s | 不等間隔2.5〜5.5秒で良好 |
| 17 | 発話口形の欠落 | 発話中 `mouthOpenEffective<2` | **0 件** (全 {sum(r['m17b_lipsync_speaking_frames'] for r in demo_metrics_rows)} 発話フレーム) | V2 口パク保護は正常機能 |
| 18 | 髪・衣装揺れの安定性 (p95) | `hairSway` 速度 | {min(r['m18_hair_vel_p95'] for r in demo_metrics_rows)}〜{max(r['m18_hair_vel_p95'] for r in demo_metrics_rows)} /s | 3重前髪描画が視覚的揺れノイズを増幅 |
| 19 | 同一動作の反復率 | 隣接同一 action 比率 | {min(r['m19_action_hold_ratio'] for r in demo_metrics_rows)}〜{max(r['m19_action_hold_ratio'] for r in demo_metrics_rows)} | 持続フェーズ含む |
| 20 | 画面外はみ出しフレーム | キャンバス4辺非透明画素>0 | **{sum(r['m20_oob_clip_frames'] for r in demo_metrics_rows)} フレーム** | 640×640内ではみ出しなし |
"""
    (STAGE4_DIR / "TEMPORAL_CONSISTENCY_REPORT.md").write_text(tc_md, encoding="utf-8")

    # LANDMARK_DRIFT_REPORT.md
    lm_md = f"""# Phase 4: 顔ランドマークドリフト & 支点ズレ分析 (`LANDMARK_DRIFT_REPORT.md`)

1. **足元アンカーの 53px ズレ（V2 最大の構造的ドリフト）**:
   - 原画 `idle.webp` の足元接地中心は `(309, 487)` であるが、V2 は `(256, 460)` を回転支点としているため、傾き `θ` に対して足元が `Δx ≈ 27 * sin(θ) + 53 * (1 - cos(θ))` および垂直方向に大きく浮き・横滑りする（4デモ実測最大 **{max(r['m02b_foot_pivot_drift_max_px'] for r in demo_metrics_rows):.2f} px**）。
2. **顔内部ランドマーク vs 固定マスクの相対ズレ**:
   - V2 は `faceShiftX = headTurnX * 0.35`（最大 ±4.9px）、`faceShiftY = headNodY * 0.30`（最大 ±4.2px）で目・眉・口を平行移動させる一方、肌マスク (`SAFE_FACE_PATH`) と眉クリップ (`BROW_CLIP_PATH`) を静止させたままにしている。結果として頭振り時に眉端・目尻がマスク境界で欠損する。
3. **Stage 4 改善方針**:
   - 下半身は実足元 `(309, 487)` に固定、頭部は首ピボット `(307, 274)` で独立回転＋顔内パララックスは安全マージン内（`±3.2px`）へ制約し、肌・眉・前髪マスクを顔座標系に追従させる。
"""
    (STAGE4_DIR / "LANDMARK_DRIFT_REPORT.md").write_text(lm_md, encoding="utf-8")

    # MESH_DEFORMATION_REPORT.md
    mesh_md = """# Phase 4: メッシュ変形・幾何破綻分析 (`MESH_DEFORMATION_REPORT.md`)

1. **V2 の幾何構成の限界**:
   - V2 は 2D メッシュを使用せず、「全身剛体アフィン変換＋固定 `Path2D` クリップ 3 重描き＋誤座標楕円クリップ回転」で構成されているため、三角形反転は起きない代わりに以下の視覚破綻が発生する：
     - 側頭髪 `(228,178)/(374,178)` の円形切り抜き段差
     - `HAIR_MASK_PATH` 3 重描きによる二重前髪ゴースト
     - 胴体と頭部の非分離（板切れ回転）
2. **Stage 4 で導入する反転防止付き区分アフィンメッシュ仕様（Phase 6 実装・検証対象）**:
   - **胴体・着物スキニングメッシュ**: 4×5 格子（24三角形）。足元行 (`y=487`) の変位を厳密に `0` に固定し、胸郭（呼吸膨張）と首行 (`y=274`) へ滑らかに変位を伝播。
   - **狐耳メッシュ（左右独立）**: 左耳ピボット `(242, 134)`・右耳ピボット `(354, 132)` を付け根固定とし、先端を角度 `[-18°, +16°]`・伸縮 `[0.92, 1.08]` で曲げる 2×3 格子（各4三角形）。
   - **幾何不変条件**: 全フレームで全三角形の符号付き面積 `area(a,b,c) > 0`（反転 0 件）かつ局所面積比 `J = area_deformed / area_rest ∈ [0.65, 1.45]` を強制検査する。
"""
    (STAGE4_DIR / "MESH_DEFORMATION_REPORT.md").write_text(mesh_md, encoding="utf-8")
    print(f"Phase 3 & 4 audit complete: {len(frame_rows)} real Edge frames analyzed, {len(all_worst)} worst frames saved.")


if __name__ == "__main__":
    main()

"""Stage 10 common utilities: constants, metrics, CIs, ScreenChangeAnalyzer port, lightweight HUD/OCR helpers.

Pure numpy/PIL (optional torch/cv2 only in GPU pipeline). No product source changes.
"""
from __future__ import annotations
import json, math, random, time
from pathlib import Path
import numpy as np

W, H, FPS = 160, 90, 2
ONSET = 8
CLIP_LEN = 20

EVENTS = [
    "normal_play", "benign_change", "menu", "loading",
    "hp_low", "heal", "warning", "attack", "enemy_spawn", "boss_spawn",
    "death", "revive", "victory", "defeat", "comeback", "reward",
    "mission_progress", "repeated_failure",
]
EVENT_INDEX = {e: i for i, e in enumerate(EVENTS)}
# Binary "important" excludes normal play, benign UI motion, menu and loading (low emotional importance).
IMPORTANT_EVENTS = ["hp_low", "heal", "warning", "attack", "enemy_spawn", "boss_spawn",
                    "death", "revive", "victory", "defeat", "comeback", "reward",
                    "mission_progress", "repeated_failure"]
NON_IMPORTANT_EVENTS = ["normal_play", "benign_change", "menu", "loading"]
FRAME_LABELS = ["advantage", "danger", "healing", "win", "loss", "repeated_failure", "improvement", "sudden_change", "comeback", "calm"]
EVENT_IMPORTANCE_PRIOR = {
    "normal_play": 0.02, "benign_change": 0.05, "menu": 0.30, "loading": 0.18,
    "mission_progress": 0.50, "reward": 0.62, "heal": 0.58, "warning": 0.72,
    "attack": 0.60, "enemy_spawn": 0.58, "hp_low": 0.82, "boss_spawn": 0.88,
    "death": 0.95, "revive": 0.78, "comeback": 0.93, "victory": 0.98,
    "defeat": 0.95, "repeated_failure": 0.90,
}
EVENT_DESCRIPTION = {
    "normal_play": "no meaningful UI event; ordinary background motion",
    "benign_change": "camera pan/zoom/flash/fade/lighting without HUD or state change",
    "menu": "pause/main menu overlay opened",
    "loading": "loading screen/bar visible",
    "hp_low": "player HP dropped into low range",
    "heal": "player HP recovered",
    "warning": "warning banner/alert shown",
    "attack": "attack impact/projectile event visible",
    "enemy_spawn": "enemy marker/appearance visible",
    "boss_spawn": "boss health bar/name banner appeared",
    "death": "player death overlay/state visible",
    "revive": "revive/retry/resurrection state visible",
    "victory": "victory banner/result screen visible",
    "defeat": "defeat/game-over banner visible",
    "comeback": "HP/score reversed from low/danger to favorable state",
    "reward": "reward popup/currency/chest obtained",
    "mission_progress": "mission/quest progress advanced",
    "repeated_failure": "attempt/retry counter shows repeated failure",
}

def sj(path, obj):
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")

def lj(path, default=None):
    try: return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception: return default

# ---------------- statistics ----------------

def auroc(y, s):
    y = np.asarray(y).astype(int); s = np.asarray(s, dtype=np.float64)
    if len(y) == 0 or len(np.unique(y)) < 2: return None
    order = np.argsort(s, kind="mergesort"); ranks = np.empty(len(s), np.float64); i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and s[order[j + 1]] == s[order[i]]: j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1.0; i = j + 1
    n1 = int((y == 1).sum()); n0 = len(y) - n1
    return float((ranks[y == 1].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))

def average_precision(y, s):
    y = np.asarray(y).astype(int); s = np.asarray(s, dtype=np.float64)
    if len(y) == 0 or y.sum() == 0: return None
    order = np.argsort(-s, kind="mergesort"); y = y[order]; s = s[order]
    tp = np.cumsum(y); fp = np.cumsum(1 - y); prec = tp / np.maximum(1, tp + fp)
    # average precision with tie handling (step interpolation)
    distinct = np.where(np.diff(s) != 0)[0]
    idx = np.r_[distinct, len(s) - 1]
    return float(np.sum((prec[idx] * np.diff(np.r_[0, tp[idx]]))) / max(1, y.sum()))

def wilson_ci(k, n, z=1.959963984540054):
    if n <= 0: return [None, None]
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(max(0.0, p * (1 - p) / n + z * z / (4 * n * n))) / d
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]

def bootstrap_ci(y, s, metric, n_boot=400, seed=1101, alpha=0.05):
    y = np.asarray(y); s = np.asarray(s)
    if len(y) == 0: return [None, None]
    rng = np.random.RandomState(seed); vals = []
    for _ in range(n_boot):
        idx = rng.randint(0, len(y), len(y))
        v = metric(y[idx], s[idx])
        if v is not None and np.isfinite(v): vals.append(v)
    if not vals: return [None, None]
    return [round(float(np.percentile(vals, 100 * alpha / 2)), 4), round(float(np.percentile(vals, 100 * (1 - alpha / 2))), 4)]

def binary_metrics(y, pred):
    y = np.asarray(y).astype(int); pred = np.asarray(pred).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum()); fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum()); tn = int(((pred == 0) & (y == 0)).sum())
    p = tp / max(1, tp + fp); r = tp / max(1, tp + fn); f1 = 2 * p * r / max(1e-9, p + r)
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": round(float(p), 4), "recall": round(float(r), 4),
            "f1": round(float(f1), 4), "accuracy": round(float((tp + tn) / max(1, len(y))), 4),
            "specificity": round(float(tn / max(1, tn + fp)), 4)}

def best_threshold(y, s, metric="f1"):
    y = np.asarray(y).astype(int); s = np.asarray(s, dtype=float)
    grid = np.unique(np.quantile(s, np.linspace(0.02, 0.98, 97)))
    best = None
    for th in grid:
        pred = (s >= th).astype(int); m = binary_metrics(y, pred)
        val = m[metric]
        if best is None or val > best[1]: best = (float(th), float(val), m)
    return best

def confusion_matrix(y, pred, labels):
    labels = list(labels); idx = {l: i for i, l in enumerate(labels)}
    cm = np.zeros((len(labels), len(labels)), dtype=np.int64)
    for a, b in zip(y, pred):
        if a in idx and b in idx: cm[idx[a], idx[b]] += 1
    return cm

def macro_f1_from_cm(cm):
    cm = np.asarray(cm); f1s = []
    for i in range(len(cm)):
        tp = cm[i, i]; fp = cm[:, i].sum() - tp; fn = cm[i, :].sum() - tp
        f1s.append(2 * tp / max(1, 2 * tp + fp + fn))
    return float(np.mean(f1s))

def episode_count(mask, min_gap=2):
    idx = np.where(np.asarray(mask).astype(bool))[0]
    if len(idx) == 0: return 0
    ep = 1
    for a, b in zip(idx[:-1], idx[1:]):
        if b - a > min_gap: ep += 1
    return ep

# ---------------- portable ScreenChangeAnalyzer port (Stage 9 product logic) ----------------

def _luma_grid(frame_u8, gw=64, gh=36):
    """Exact block-average luminance grid (integral-image vectorized, same bounds as ScreenChangeAnalyzer.Grid)."""
    h, w = frame_u8.shape[:2]
    f = frame_u8.astype(np.float64)
    luma = 0.299 * f[..., 0] + 0.587 * f[..., 1] + 0.114 * f[..., 2]
    sat = np.zeros((h + 1, w + 1), np.float64)
    sat[1:, 1:] = luma.cumsum(0).cumsum(1)
    y0 = np.array([gy * h // gh for gy in range(gh)]); y1 = np.array([min(h, max(y0[gy] + 1, (gy + 1) * h // gh)) for gy in range(gh)])
    x0 = np.array([gx * w // gw for gx in range(gw)]); x1 = np.array([min(w, max(x0[gx] + 1, (gx + 1) * w // gw)) for gx in range(gw)])
    x0g, x1g = x0[None, :], x1[None, :]; y0g, y1g = y0[:, None], y1[:, None]
    total = sat[y1g, x1g] - sat[y0g, x1g] - sat[y1g, x0g] + sat[y0g, x0g]
    count = (y1g - y0g) * (x1g - x0g)
    return (total / np.maximum(1, count)).astype(np.float32)

def screen_change_analyze(prev_grid, curr_grid):
    """Faithful pure-numpy port of dev.muse.plus.ScreenChangeAnalyzer.analyze (Stage 9 product)."""
    if prev_grid is None or curr_grid is None: return None
    if prev_grid.shape != curr_grid.shape:
        return {"kind": "MOTION", "globalDiff": 0, "max": 0, "hudDiff": 0, "subDiff": 0, "centerDiff": 0,
                "panResidual": 0, "panDx": 0, "panDy": 0, "confidence": 0, "important": False}
    h, w = prev_grid.shape
    hud_end = max(1, h // 4); sub_start = min(h - 1, (h * 7) // 10)
    d = np.abs(prev_grid - curr_grid) / 255.0
    total = float(d.mean()); mx = float(d.max())
    hud = float(d[:hud_end].mean()) if hud_end > 0 else 0.0
    sub = float(d[sub_start:].mean()) if sub_start < h else 0.0
    center = float(d[hud_end:sub_start].mean()) if sub_start > hud_end else 0.0
    best_dx = 0; best_dy = 0; best_res = total
    margin_x = max(1, w // 8); margin_y = max(1, h // 8); rng = max(1, min(3, min(w, h) // 6))
    for dy in range(-rng, rng + 1):
        for dx in range(-rng, rng + 1):
            if dx == 0 and dy == 0: continue
            x0 = max(0, -dx) + (margin_x if dx == 0 else 0); x1 = min(w, w - dx)
            y0 = max(0, -dy) + (margin_y if dy == 0 else 0); y1 = min(h, h - dy)
            if x1 - x0 < max(4, w // 3) or y1 - y0 < max(3, h // 3): continue
            a = prev_grid[y0:y1:2, x0:x1:2]; b = curr_grid[y0 + dy:y1 + dy:2, x0 + dx:x1 + dx:2]
            if a.size == 0 or a.shape != b.shape: continue
            res = float(np.abs(a - b).mean() / 255.0)
            if res < best_res - 0.005: best_res = res; best_dx = dx; best_dy = dy
    conf = float(max(0.0, min(1.0, max(total * 1.4, max(hud, sub, 1 - best_res)))))
    if total < 0.012 and mx < 0.035:
        return {"kind": "STATIC", "globalDiff": total, "max": mx, "hudDiff": hud, "subDiff": sub, "centerDiff": center,
                "panResidual": best_res, "panDx": 0, "panDy": 0, "confidence": float(max(0, min(1, 1 - total * 10))), "important": False}
    if (best_dx != 0 or best_dy != 0) and best_res < 0.06 and best_res < total * 0.68:
        vertical = abs(best_dy) > abs(best_dx)
        kind = "SCROLL" if (vertical and sub > 0.015) else "CAMERA_PAN"
        return {"kind": kind, "globalDiff": total, "max": mx, "hudDiff": hud, "subDiff": sub, "centerDiff": center,
                "panResidual": best_res, "panDx": best_dx, "panDy": best_dy,
                "confidence": float(max(0, min(1, 1 - best_res * 4))), "important": False}
    if total > 0.42 or (mx > 0.62 and total > 0.26):
        return {"kind": "SCENE_CUT", "globalDiff": total, "max": mx, "hudDiff": hud, "subDiff": sub, "centerDiff": center,
                "panResidual": best_res, "panDx": 0, "panDy": 0, "confidence": float(max(0, min(1, .5 + total))), "important": True}
    if hud > 0.045 and hud > sub * 1.35 and hud > center * 1.35:
        return {"kind": "HUD", "globalDiff": total, "max": mx, "hudDiff": hud, "subDiff": sub, "centerDiff": center,
                "panResidual": best_res, "panDx": 0, "panDy": 0, "confidence": float(max(0, min(1, .45 + hud * 2))), "important": True}
    if sub > 0.055 and sub > hud * 1.4 and sub > center * 1.25 and total < 0.30:
        return {"kind": "SUBTITLE", "globalDiff": total, "max": mx, "hudDiff": hud, "subDiff": sub, "centerDiff": center,
                "panResidual": best_res, "panDx": 0, "panDy": 0, "confidence": float(max(0, min(1, .4 + sub * 2))), "important": False}
    if mx > 0.40 and center < 0.08:
        return {"kind": "HUD", "globalDiff": total, "max": mx, "hudDiff": hud, "subDiff": sub, "centerDiff": center,
                "panResidual": best_res, "panDx": 0, "panDy": 0, "confidence": float(max(0, min(1, .35 + mx))), "important": False}
    return {"kind": "MOTION", "globalDiff": total, "max": mx, "hudDiff": hud, "subDiff": sub, "centerDiff": center,
            "panResidual": best_res, "panDx": best_dx, "panDy": best_dy, "confidence": float(max(0, min(1, .25 + total * 1.5))), "important": False}

# ---------------- cheap HUD/region tracking features ----------------

def hud_region_features(prev_u8, cur_u8):
    """Adaptive HUD region tracking baseline F (no fixed coordinates): edge/colour/brightness change in border bands."""
    p = prev_u8.astype(np.float32) / 255.0; c = cur_u8.astype(np.float32) / 255.0
    diff = np.mean(np.abs(c - p), 2)
    h, w = diff.shape
    bands = {"top": diff[:max(1, h // 4)], "bottom": diff[int(h * 0.7):], "left": diff[:, :max(1, w // 5)],
             "right": diff[:, -max(1, w // 5):], "center": diff[max(1, h // 4):int(h * 0.7), max(1, w // 5):-max(1, w // 5)]}
    means = {k: float(v.mean()) if v.size else 0.0 for k, v in bands.items()}
    # compact HUD-like change: max border band minus center; colorfulness change in top/bottom bands
    border = max(means["top"], means["bottom"], means["left"], means["right"])
    color_delta = float(np.mean(np.abs(c.max(2) - c.min(2)) - (p.max(2) - p.min(2))))
    # text/edge density change (high-frequency vertical gradient)
    def edge_energy(x): return float(np.mean(np.abs(np.diff(x.mean(2), axis=1))))
    ep = edge_energy(p); ec = edge_energy(c)
    # row/column profile change to localize overlays
    row = np.abs(c.mean((1, 2)) - p.mean((1, 2)))
    col = np.abs(c.mean((0, 2)) - p.mean((0, 2)))
    return {"global_mae": float(diff.mean()), "max_band": border, "top": means["top"], "bottom": means["bottom"],
            "left": means["left"], "right": means["right"], "center": means["center"], "border_minus_center": border - means["center"],
            "color_delta": color_delta, "edge_delta": ec - ep, "row_max": float(row.max()), "col_max": float(col.max())}

def ocr_text_tokens(text):
    import re
    return [t.lower() for t in re.findall(r"[A-Za-z0-9]+", text or "")]

OCR_KEYWORDS = {
    "warning": ["warning", "alert", "caution", "危険", "警告", "注意", "警报", "小心"],
    "victory": ["victory", "win", "clear", "勝利", "クリア", "胜利", "获胜"],
    "defeat": ["defeat", "game over", "dead", "敗北", "ゲームオーバー", "失败", "败北"],
    "loading": ["loading", "now loading", "読み込み", "ロード", "加载", "载入"],
    "menu": ["menu", "start", "options", "settings", "continue", "quit", "メニュー", "スタート", "開始", "菜单", "开始", "选项"],
    "revive": ["revive", "retry", "respawn", "復活", "リトライ", "复活", "重试"],
    "reward": ["reward", "coin", "gold", "item", "報酬", "獲得", "奖励", "金币"],
    "boss": ["boss", "王", "ボス", "首领", "头目"],
    "mission": ["mission", "quest", "objective", "ミッション", "クエスト", "任务", "目标"],
    "hp": ["hp", "health", "life", "体力", "生命", "血量"],
}

def ocr_rule_features(text):
    t = (text or "").lower()
    nums = [int(x) for x in ocr_text_tokens(t) if x.isdigit()]
    cue = {k: int(any(w in t for w in ws)) for k, ws in OCR_KEYWORDS.items()}
    return {"n_numbers": len(nums), "numbers": nums, "cues": cue, "cue_count": sum(cue.values()), "text_len": len(t)}

def parse_teacher_json(raw):
    import re
    if not isinstance(raw, str): return None
    s = raw.strip(); m = re.search(r"\{.*\}", s, re.S)
    if not m: return None
    txt = m.group(0)
    for cand in (txt, txt.replace("'", '"'), re.sub(r",\s*}", "}", txt)):
        try: return json.loads(cand)
        except Exception: pass
    return None

def normalize_text(s):
    import unicodedata
    return " ".join(unicodedata.normalize("NFKC", s or "").strip().split())

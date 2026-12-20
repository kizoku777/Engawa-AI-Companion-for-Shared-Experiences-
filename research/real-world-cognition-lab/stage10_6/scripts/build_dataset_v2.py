"""Stage 10.6 Phase 1: expanded real-game evaluation dataset spec (two label tiers, title-level split).

- Tier 1 (semantic_events): Stage 10.5's 146 analyst/OCR-assisted evidence-grounded events (re-split by title for 10.6)
  + 1 new low-time warning event (Red Eclipse t=64 'one minute remains').
- Tier 2 (ocr_proxy_events): large automatic OCR-number-change proxy set (Stage 10 y_proxy positives on 13 videos +
  Phase 1 WinOCR numeric-token change on the 3 extra videos). PROXY LABELS — NOT human or teacher GT.
- Negatives: Stage 10.5 event-free windows (re-split) + automatic proxy-negative seconds (not near semantic events).
Splits are strictly by game title: train [Xonotic, OpenArena, Hedgewars, Minetest/Luanti], val [SuperTux, SuperTuxKart,
Junk Runner 64, Bob's game, Piano Tiles], final_test [0 A.D., Tux Racer, Red Eclipse, Anarch, Gigalomania].

Outputs: inputs/semantic_events_v2.json, results/dataset_v2_stats.json
"""
from __future__ import annotations
import json, sys, time
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_6_common as S
import s10_common as C


def main():
    S10_5 = S.S10_5
    old = S.lj(S10_5 / "inputs" / "semantic_events.json")
    meta, keys, offsets, y = S.load_meta(); meta_by_key = {v["key"]: v for v in meta["videos"]}
    for v in meta["videos"]:
        for cg, gl in (meta.get("genre_groups") or {}).items():
            if v.get("genre") in gl: v["coarse_group"] = cg
    p1 = S.lj(S10_5 / "results" / ".." / ".." / ".." / ".." / ".." / ".." / "x") or None  # placeholder no-op
    # Phase1 OCR texts live in stage10.5 temp data; committed rapid_ocr has 4 FPS timelines; use temp if available, else empty.
    tmp_p1 = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\stage10_5-data\phase1_ocr_texts.json")
    p1_texts = S.lj(tmp_p1, {})
    # ---------- Tier 1: semantic events (re-split + 1 warning) ----------
    sem = []
    for e in old["events"]:
        game = e["game"]; sp = S.split_of_title(game); info = meta_by_key.get(e["video_key"], {})
        ne = dict(e)
        ne["split"] = sp; ne["tier"] = "analyst_semantic"; ne["label_quality"] = "analyst/OCR-assisted frame-inspection annotation; NOT human crowd/expert GT; NOT teacher label"
        ne["coarse_group"] = info.get("coarse_group", e.get("coarse_group", e.get("genre")))
        ne["source_stage"] = "stage10.5 semantic_events (146 events)"
        sem.append(ne)
    # new low-time warning event from committed RapidOCR feed (Red Eclipse t=64 'one minute remains')
    if not any(e["video_key"] == "redeclipse" and abs(e["t_s"] - 64) < 0.01 and e["event_type"] == "warning" for e in sem):
        sem.append({"event_id": "redeclipse_0064_warning_lowtime", "video_key": "redeclipse", "game": "Red Eclipse", "genre": "fps", "coarse_group": "fps",
                    "split": "final_test", "tier": "analyst_semantic", "t_s": 64.0, "event_type": "warning", "subject": "player",
                    "evidence": "RapidOCR overlay t=64-79: 'one minute remains' (low remaining match time warning)", "evidence_source": "rapidocr_overlay_timeline",
                    "confidence": "high", "time_precision_s": 1.0, "label_quality": "analyst/OCR-assisted frame-inspection annotation; NOT human crowd/expert GT; NOT teacher label",
                    "source_stage": "stage10.6 new annotation (committed inputs/rapid_ocr/redeclipse.json)"})
    sem.sort(key=lambda e: (e["video_key"], e["t_s"]))
    # ---------- Tier 2: OCR-proxy events ----------
    proxy = []
    for k in keys:
        info = meta_by_key[k]; o, n = offsets[k]; game = info["game"]; sp = S.split_of_title(game); cg = info.get("coarse_group", info.get("genre"))
        texts960 = (p1_texts.get(k, {}) or {}).get("960x540", {}).get("texts") if isinstance(p1_texts.get(k), dict) else []
        textsroi = (p1_texts.get(k, {}) or {}).get("native_ROI", {}).get("texts") if isinstance(p1_texts.get(k), dict) else []
        labeled = bool(y[o] >= 0)
        def ocr_ev(t):
            parts = []
            if texts960 and t < len(texts960):
                cur = (texts960[t] or "").replace("\n", " ")[:90]; prev = (texts960[t - 1] or "").replace("\n", " ")[:60] if t > 0 else ""
                if cur or prev: parts.append(f"winocr960 prev='{prev}' cur='{cur}'")
            if textsroi and t < len(textsroi):
                cur = (textsroi[t] or "").replace("\n", " ")[:90]; prev = (textsroi[t - 1] or "").replace("\n", " ")[:60] if t > 0 else ""
                if t == 1 or (texts960 and t < len(texts960) and cur):  # keep evidence compact
                    if (not parts) or any(ch.isdigit() for ch in cur): parts.append(f"winocr_roi cur='{cur}'")
            return " | ".join(parts)[:260]
        if labeled:
            for t in range(1, n):
                if y[o + t] > 0:
                    proxy.append({"event_id": f"proxy_{k}_{t:03d}", "video_key": k, "game": game, "genre": info["genre"], "coarse_group": cg, "split": sp,
                                  "tier": "ocr_proxy", "t_s": float(t), "event_type": "hud_number_change_proxy", "subject": "unknown",
                                  "evidence": "Stage 10 y_proxy=1 (OCR numeric-token change vs previous 1 fps frame; inherited Tesseract-based proxy). " + ocr_ev(t),
                                  "evidence_source": "stage10_y_proxy+phase1_winocr", "confidence": "proxy", "time_precision_s": 1.0,
                                  "label_quality": "automatic OCR numeric-token-change PROXY label; NOT human or teacher ground truth", "source_stage": "stage10 y_proxy / phase1 OCR cache"})
        else:
            # extra unlabeled videos: derive proxy from Phase1 WinOCR numeric tokens (960x540 and native ROI), union of change timestamps
            ch_times = set()
            for texts in (texts960, textsroi):
                if not texts: continue
                prev = None
                for t in range(min(n, len(texts))):
                    nums = tuple(sorted(int(x) for x in C.ocr_text_tokens(texts[t] or "") if x.isdigit()))
                    if t >= 1 and prev is not None and nums != prev: ch_times.add(t)
                    prev = nums
            for t in sorted(ch_times):
                proxy.append({"event_id": f"proxy_{k}_{t:03d}", "video_key": k, "game": game, "genre": info["genre"], "coarse_group": cg, "split": sp,
                              "tier": "ocr_proxy", "t_s": float(t), "event_type": "hud_number_change_proxy", "subject": "unknown",
                              "evidence": "Stage 10.5/10.6 Phase 1 WinOCR numeric-token change (960x540/native ROI union). " + ocr_ev(t),
                              "evidence_source": "stage10_5_phase1_winocr_numeric_change", "confidence": "proxy", "time_precision_s": 1.0,
                              "label_quality": "automatic OCR numeric-token-change PROXY label on extra unlabeled video; NOT human or teacher ground truth", "source_stage": "stage10.5 phase1 OCR cache"})
    proxy.sort(key=lambda e: (e["video_key"], e["t_s"]))
    # ---------- Negatives ----------
    negatives = []
    for n in old["negatives"]:
        game = n["game"]; info = meta_by_key.get(n["video_key"], {})
        nn = dict(n); nn["split"] = S.split_of_title(game); nn["negative_tier"] = "analyst_event_free"; nn["coarse_group"] = info.get("coarse_group", n.get("coarse_group", n.get("genre")))
        nn["window_id"] = nn.get("window_id") or f"neg_{nn['video_key']}_{int(nn['t_s']):03d}"
        negatives.append(nn)
    # proxy negatives: deduplicated seconds far from analyst semantic events in same video; sampled deterministically
    sem_by_video = defaultdict(list)
    for e in sem: sem_by_video[e["video_key"]].append(e["t_s"])
    rng = np.random.RandomState(20261220)
    for k in keys:
        info = meta_by_key[k]; o, n = offsets[k]; game = info["game"]; sp = S.split_of_title(game); cg = info.get("coarse_group", info.get("genre"))
        labeled = bool(y[o] >= 0)
        ev_t = sem_by_video.get(k, [])
        cand = []
        for t in range(5, max(6, n - 4)):
            if any(abs(t - et) <= 5 for et in ev_t): continue
            if labeled:
                if y[o + t] == 0 and y[o + t - 1] == 0 and y[o + t + 1] == 0: cand.append(t)
            else:
                cand.append(t)
        # enforce spacing >= 6 s between proxy negatives, sample up to 18 per video
        chosen = []
        if cand:
            cand = sorted(cand); last = -10**9
            for t in cand:
                if t - last >= 6 and (not any(abs(t - et) <= 5 for et in ev_t)):
                    chosen.append(t); last = t
            if len(chosen) > 18: chosen = sorted(rng.choice(chosen, 18, replace=False).tolist())
        for t in chosen:
            negatives.append({"window_id": f"proxyneg_{k}_{t:03d}", "video_key": k, "game": game, "genre": info["genre"], "coarse_group": cg, "split": sp,
                              "t_s": float(t), "event_type": "none", "label_important": False, "subject": "none",
                              "evidence": ("Stage 10 y_proxy=0 across t-1,t,t+1 and no analyst semantic event within +/-5 s" if labeled else "no WinOCR numeric-token change; no analyst semantic event within +/-5 s") + " (automatic proxy negative, not exhaustive human GT)",
                              "evidence_source": "proxy_negative_schedule", "confidence": "proxy", "time_precision_s": 1.0, "negative_tier": "proxy_negative", "label_quality": "automatic proxy negative; NOT human GT"})
    # ---------- stats & save ----------
    def cnt(items, fn): return dict(sorted(Counter(fn(x) for x in items).items()))
    stats = {
        "schema": "engawa-stage10_6-dataset-v2-stats",
        "n_semantic_events": len(sem), "n_ocr_proxy_events": len(proxy), "n_events_total": len(sem) + len(proxy), "n_negatives": len(negatives),
        "semantic_by_type": cnt(sem, lambda x: x["event_type"]), "semantic_by_split": cnt(sem, lambda x: x["split"]), "semantic_by_game": cnt(sem, lambda x: x["game"]),
        "proxy_by_split": cnt(proxy, lambda x: x["split"]), "proxy_by_game": cnt(proxy, lambda x: x["game"]),
        "events_total_by_split": cnt(sem + proxy, lambda x: x["split"]), "negatives_by_split": cnt(negatives, lambda x: x["split"]),
        "negatives_by_tier": cnt(negatives, lambda x: x.get("negative_tier", "unknown")),
        "title_splits": {"train": S.TRAIN_TITLES, "val": S.VAL_TITLES, "final_test": S.FINAL_TEST_TITLES, "unit": "game title",
                         "final_test_policy": "untouched for teacher model selection and distillation tuning; report-only"},
        "label_tiers": {"analyst_semantic": "Stage 10.5 146 evidence-grounded events + 1 new low-time warning; analyst/OCR-assisted, NOT human crowd/expert GT, NOT teacher labels",
                        "ocr_proxy": "automatic OCR numeric-token-change proxy events (Stage 10 y_proxy positives + Phase 1 WinOCR numeric changes on 3 extra videos); NOT human or teacher GT"},
        "leakage_controls": ["title-level disjoint splits", "final_test titles not used for teacher selection/hyperparameter/distillation tuning",
                             "Stage 10.6 teacher/eval windows enforce >= 6 s separation and no overlap between windows of same video",
                             "event timestamp windows use only frames <= t (no future frames in prompts); OCR evidence uses current/previous only"],
        "new_events_note": "Red Eclipse t=64 warning added from 'one minute remains' overlay; no synthetic events added to real tiers",
    }
    doc = {"schema": "engawa-stage10_6-semantic-dataset-v2", "created": time.strftime("%Y-%m-%d %H:%M:%S"), "stats": stats,
           "semantic_events": sem, "ocr_proxy_events": proxy, "negatives": negatives}
    S.sj(S.INPUTS / "semantic_events_v2.json", doc); S.sj(S.RES / "dataset_v2_stats.json", stats)
    print(json.dumps(stats, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

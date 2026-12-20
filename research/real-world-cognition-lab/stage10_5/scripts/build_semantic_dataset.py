"""Stage 10.5 Phase 2: build the evidence-grounded real-game semantic event dataset (JSON spec + compact evidence thumbnails).

IMPORTANT: annotations are analyst/OCR-assisted frame-inspection labels with timestamps and visible evidence. They are NOT
crowd/expert human ground truth and NOT teacher-VLM outputs. Teacher pseudo-labels (if any) are kept separate.

Outputs:
  inputs/semantic_events.json          (events, videos, splits, protocol, negatives, stats)
  fixtures/semantic_evidence.npz       (event_id -> JPEG thumbnail max width 480 at event time; for review/traceability)
  results/semantic_dataset_stats.json
"""
from __future__ import annotations
import hashlib, json, os, re, sys, difflib, time
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_5_common as S

OCR_DIR = S.INPUTS / "rapid_ocr" if (S.INPUTS / "rapid_ocr" / "redeclipse.json").exists() else (S.DATA_TMP / "rapid_ocr")
PHASE1_OCR = S.DATA_TMP / "phase1_ocr_texts.json"


def mk(video_events, key, split, meta_by_key, source):
    out = []
    info = meta_by_key[key]
    for i, e in enumerate(video_events):
        ev = {"video_key": key, "game": info["game"], "genre": info["genre"], "coarse_group": meta_by_key[key].get("coarse_group", info["genre"]),
              "split": split, "t_s": float(e["t"]), "event_type": e["type"], "subject": e.get("subject", "player"),
              "evidence": e["evidence"], "evidence_source": e.get("source", source), "confidence": e.get("confidence", "high"),
              "time_precision_s": float(e.get("precision", 1.0))}
        if "window" in e: ev["window"] = e["window"]
        out.append(ev)
    return out


def curated_xonotic():
    E = []
    def add(t, ty, ev, subj="player", conf="high"): E.append({"t": t, "type": ty, "evidence": ev, "subject": subj, "confidence": conf})
    for t, a, b in [(9, 107, 92), (11, 92, 67), (57, 100, 85), (63, 70, 29), (101, 91, 70), (137, 100, 30), (170, 121, 64), (172, 64, 9)]:
        add(t, "damage", f"bottom-left health HUD drops {a}->{b} between 1 s samples (Xonotic HUD strip review)")
    for t, a, b in [(29, 92, 118), (35, 113, 127), (68, 21, 31), (75, 54, 68), (112, 82, 93), (144, 41, 56), (159, 89, 114)]:
        add(t, "heal", f"bottom-left health HUD rises {a}->{b} between 1 s samples (health/pickup recovery)")
    for t, a, b in [(16, 20, 21), (66, 21, 22), (83, 22, 23), (101, 23, 24), (106, 24, 25), (127, 25, 26), (137, 26, 27), (163, 27, 28), (171, 28, 30)]:
        add(t, "reward", f"top-right player score/frag counter rises {a}->{b} (RapidOCR scoreboard timeline)")
    add(65, "warning", "health HUD at 21 with red critical-low-health styling (after 29 at t=63)")
    add(172, "warning", "health HUD at 9 with red critical-low-health styling")
    add(180, "death", "health HUD 9 persists through t=179 then HUD/death frame at t=180; t=181 respawn HUD resets to health 100 / top status 15")
    add(181, "revive", "after death frame, respawn restores gameplay HUD health 100 and status 15 at t=181")
    add(75, "comeback", "health recovery from 21 at t=65 to 68 at t=75 while score continues to rise", "player")
    return E


def curated_openarena():
    E = []
    def add(t, ty, ev, subj="player", conf="high"): E.append({"t": t, "type": ty, "evidence": ev, "subject": subj, "confidence": conf})
    for t, a, b in [(5, 65, 20), (18, 144, 133), (27, 120, 105), (29, 104, 33), (42, 25, 2), (60, 121, 104), (68, 96, 34), (71, 34, 18), (85, 123, 99)]:
        add(t, "damage", f"bottom-center health HUD drops {a}->{b} between 1 s samples (OpenArena HUD strip review)")
    for t, a, b in [(10, 20, 45), (16, 45, 145), (51, 2, 27), (57, 27, 127)]:
        add(t, "heal", f"bottom-center health HUD rises {a}->{b} between 1 s samples (health/mega-health pickup)")
    for t, n, who in [(4, 10, "Skelebot"), (24, 11, "Skelebot"), (27, 12, "Angelyss"), (50, 13, "Sorceress"), (63, 14, "Sorceress"), (69, 15, "Sorceress"), (71, 16, "Skelebot"), (86, 17, "Sorceress"), (89, 18, "Angelyss"), (95, 19, "Skelebot")]:
        add(t, "reward", f"RapidOCR center HUD message 'You fragged {who}' / '1st place with {n}' (frag score -> {n})")
    add(5, "warning", "health HUD drops to 20 (low-health yellow/red HUD styling)")
    add(45, "warning", "health HUD at 2 with red critical styling (sustained t=42-50)")
    add(71, "warning", "health HUD at 18 with red critical styling")
    add(80, "death", "death overlay 'Respawn in: 1.05' at t=80 and respawn countdown at t=81 (RapidOCR); HUD health 18 before")
    add(82, "revive", "respawn restores gameplay with HUD health 125 after overlay disappears")
    add(57, "comeback", "health recovery from critical 2 (t=42-50) to 27 at t=51 and 127 at t=57 without death")
    return E


def curated_redeclipse():
    E = []
    def add(t, ty, ev, subj="player", conf="high"): E.append({"t": t, "type": ty, "evidence": ev, "subject": subj, "confidence": conf})
    for t, a, b in [(24, 100, 82), (62, 87, 47), (74, 58, 16), (109, 100, 70), (111, 70, 19)]:
        add(t, "damage", f"bottom-left health HUD (RapidOCR HUD-crop timeline) drops {a}->{b} between 1 s samples")
    add(41, "heal", "bottom-left health HUD rises 100->107->128 over t=41-44 (health regeneration/pickup)")
    add(65, "heal", "bottom-left health HUD recovers 47->79 over t=62-70")
    add(27, "death", "RapidOCR 'Fragged: Down for 4.9' / 'Press MOUSE1 to enter respawn queue' at t=27-28; HUD/loadout gap until t=35", "player")
    add(74, "death", "health HUD crashes to 16 at t=74 then HUD gap t=75-82; OCR 'Fragged: Down for 4.0' at t=78", "player")
    add(115, "death", "health HUD 13 at t=114 then HUD gap t=115-119; OCR 'Fragged: Down for 4.8' and respawn text at t=116", "player")
    add(36, "revive", "HUD returns with health 100 after first death/loadout gap (t=36)", "player")
    add(83, "retry", "second respawn/retry attempt: HUD returns with health 100 at t=83 after death at t=74", "player")
    add(120, "retry", "third respawn/retry attempt: HUD returns with health 100 at t=120 after death at t=115", "player")
    add(112, "warning", "health HUD critical 17-19 with low-health HUD styling (t=111-114)")
    add(125, "victory", "RapidOCR intermission/match-end banner 'team alpha won the match with a total score of 5' (player is on team alpha per t=14 HUD message 'You are on team alpha')", "team")
    add(57, "reward", "RapidOCR objective feed 'captured the omega flag for team alpha (score: 5)' / team score increased to 5", "team")
    add(42, "reward", "RapidOCR objective feed 'captured the alpha flag for team omega (score: 3)'", "team")
    add(27, "reward", "RapidOCR kill feed 'Stark double-killing 1.53m (84)' (multi-kill reward)", "feed_reported", "medium")
    add(70, "comeback", "after respawn, health HUD recovers 47 at t=62 -> 79 at t=70 while match continues", "player")
    return E


def curated_anarch():
    E = []
    def add(t, ty, ev, subj="player", conf="high"): E.append({"t": t, "type": ty, "evidence": ev, "subject": subj, "confidence": conf})
    add(23, "damage", "red screen-border hit vignette visible at t=22-23 (Anarch frame sheet)")
    add(24, "reward", "bottom HUD ammo/weapon pickup: ammo 30->40 and green pickup bar at t=23-24", "player", "medium")
    add(29, "reward", "explosion sprite/puffs at t=28-30 indicate enemy hit/destroyed (frame sheet)", "feed_reported", "medium")
    add(33, "reward", "green weapon/ammo pickup bar appears with ammo ->42 at t=33", "player", "medium")
    add(37, "reward", "green pickup bar appears with ammo ->56 at t=37", "player", "medium")
    add(52, "damage", "HUD health drops 100->92 with red flashing HUD bar at t=52-53 (Anarch HUD strip)", "player", "high")
    add(53, "warning", "red HUD alert bar flashes during damage (t=52-54)", "player", "high")
    add(67, "reward", "large explosion/hit sprite cluster at t=66-68 (frame sheet)", "feed_reported", "medium")
    add(83, "damage", "red border/hit flash and explosion near player at t=82-84", "player", "medium")
    add(88, "reward", "explosion/hit sprites at t=88 (frame sheet)", "feed_reported", "medium")
    add(91, "victory", "green 'LEVEL DONE' banner and EXIT sign shown from t=91 onward", "player", "high")
    return E


def parse_redeclipse_feed(meta_by_key):
    p = OCR_DIR / "redeclipse.json"
    if not p.exists(): return []
    d = json.loads(p.read_text(encoding="utf-8"))
    words = ['sprayed', 'sliced', 'blown', 'terminal dose', 'impaled', 'scrambled', 'laser shock', 'shrapnel', 'fatally', 'residency pass']
    def clean(t):
        t = t.lower(); t = re.sub(r'\d+(\.\d+)?\s*m', '', t); t = re.sub(r'\([^)]*\)', '', t); t = re.sub(r'[^a-z ]', ' ', t); return ' '.join(t.split())
    tracks = []
    for fr in d["frames"]:
        t = fr["t"]
        for txt, box in zip(fr["texts"], fr["boxes"]):
            x0, y0, x1, y1 = box; tl = txt.lower()
            if y0 < 110 and x0 < 620 and any(w in tl for w in words) and 'by' in tl:
                c = clean(txt)
                if len(c.split()) < 4: continue
                best = None
                for i, tr in enumerate(tracks):
                    if t - tr["t_end"] > 2: continue
                    if difflib.SequenceMatcher(None, tr["last"], c).ratio() > 0.58: best = i; break
                if best is None:
                    tracks.append({"t": t, "t_end": t, "last": c, "texts": [txt], "n": 1})
                else:
                    tr = tracks[best]; tr["t_end"] = t; tr["last"] = c; tr["n"] += 1
                    if len(tr["texts"]) < 3: tr["texts"].append(txt)
    # filter fragments: require a likely victim token before 'was'/'needed'/'tested' and >=4 words; drop generic fragments
    evs = []
    for tr in tracks:
        txt = max(tr["texts"], key=len)
        tl = txt.lower()
        if tl.strip().startswith('was '): continue
        # require at least two words before 'was'/'needed'/'tested' OR known victim names
        pre = re.split(r'\bwas\b|\bneeded\b|\btested\b', tl)[0].strip()
        if len(pre.split()) < 2 and not any(v in pre for v in ['stark', 'dante', 'kornspitz', 'bigrobi', 'konfoozed', 'kunjanim', 'samsara', 'mariogrows', 'vegavolt', 'aplayer']):
            continue
        # skip if it is a flag/objective line
        if 'flag' in tl: continue
        info = meta_by_key["redeclipse"]
        evs.append({"video_key": "redeclipse", "game": info["game"], "genre": info["genre"], "coarse_group": meta_by_key["redeclipse"].get("coarse_group", info["genre"]),
                    "split": "test_title", "t_s": float(tr["t"]), "event_type": "death", "subject": "feed_reported",
                    "evidence": f"RapidOCR top-left kill feed (visible {tr['t']}-{tr['t_end']}s): '{txt[:180]}'", "evidence_source": "rapidocr_kill_feed",
                    "confidence": "medium", "time_precision_s": 1.0})
    return evs


def main():
    meta, keys, offsets, y = S.load_meta()
    meta_by_key = {v["key"]: v for v in meta["videos"]}
    for v in meta["videos"]:
        cg = meta.get("genre_groups", {})
        g = v.get("genre", "")
        for k, gl in cg.items():
            if g in gl: v["coarse_group"] = k

    def split_for(key):
        game = meta_by_key[key]["game"]
        if game in S.TRAIN_TITLES: return "train_title"
        if game in S.TEST_TITLES: return "test_title"
        return "unseen_extra_title"

    events = []
    events += mk(curated_xonotic(), "xonotic", split_for("xonotic"), meta_by_key, "analyst_hud_sheet")
    events += mk(curated_openarena(), "openarena", split_for("openarena"), meta_by_key, "analyst_hud_sheet+rapidocr")
    events += mk(curated_redeclipse(), "redeclipse", split_for("redeclipse"), meta_by_key, "analyst_hud_sheet+rapidocr")
    events += mk(curated_anarch(), "anarch", split_for("anarch"), meta_by_key, "analyst_sheet")
    events += parse_redeclipse_feed(meta_by_key)
    # OCR-keyword curated events in other videos (from Phase 1 winocr cache; evidence text kept)
    p1 = json.loads(PHASE1_OCR.read_text(encoding="utf-8")) if PHASE1_OCR.exists() else {}
    def p1_text(key, setting, t):
        try: return (p1[key][setting]["texts"][t] or "").strip().replace("\n", " ")[:140]
        except Exception: return ""
    extra = [
        ("bobs_game_puzzle", 13, "victory", "player", "winocr 960x540 OCR: 'You win!'", "high"),
        ("bobs_game_puzzle", 18, "defeat", "player", "winocr native_ROI/960x540 OCR: 'defeat'", "high"),
        ("bobs_game_puzzle", 58, "defeat", "player", "winocr 960x540 OCR: 'defeat'", "high"),
        ("tuxracer_path", 61, "victory", "player", "winocr 960x540 OCR: 'FINISH'", "high"),
        ("tuxracer_path", 62, "reward", "player", "winocr 960x540 OCR: 'Race Over ... beat your'", "high"),
        ("junk_runner_64", 83, "reward", "player", "winocr 960x540/native_ROI OCR: 'Repair complete'", "high"),
        ("hedgewars", 41, "warning", "player", "winocr 960x540 OCR: '15 rounds till Sudden Death!'", "high"),
    ]
    for key, t, ty, subj, ev, conf in extra:
        info = meta_by_key[key]; sp = split_for(key)
        events.append({"video_key": key, "game": info["game"], "genre": info["genre"], "coarse_group": info.get("coarse_group", info["genre"]), "split": sp,
                       "t_s": float(t), "event_type": ty, "subject": subj, "evidence": ev, "evidence_source": "winocr_phase1_keyword", "confidence": conf, "time_precision_s": 1.0})
    # Additional analyst / RapidOCR-timeline annotations (same evidence rules; medium confidence unless noted)
    extra2 = [
        # Red Eclipse objective feed events (RapidOCR top-left feed; unique message onsets)
        ("redeclipse", 35, "reward", "team", "RapidOCR flag feed: 'SamsaraS.G returned the omega flag (time taken 0:32.259)'", "medium", "rapidocr_objective_feed"),
        ("redeclipse", 39, "reward", "team", "RapidOCR flag feed: 'SamsaraS.G secured the omega flag'", "medium", "rapidocr_objective_feed"),
        ("redeclipse", 47, "reward", "team", "RapidOCR flag feed: 'konfoozed returned the alpha flag (time taken 0:03.637)'", "medium", "rapidocr_objective_feed"),
        ("redeclipse", 62, "reward", "team", "RapidOCR flag feed: 'Alliance mariogrows secured the alpha flag'", "medium", "rapidocr_objective_feed"),
        ("redeclipse", 78, "reward", "feed_reported", "RapidOCR flag feed: 'aplayer stole the omega flag'", "medium", "rapidocr_objective_feed"),
        ("redeclipse", 85, "reward", "feed_reported", "RapidOCR flag feed: 'Stark stole the alpha flag'", "medium", "rapidocr_objective_feed"),
        ("redeclipse", 109, "reward", "team", "RapidOCR flag feed: 'Alliance mariogrows secured the alpha flag' (new occurrence at t=109)", "medium", "rapidocr_objective_feed"),
        ("redeclipse", 116, "reward", "team", "RapidOCR flag feed: 'Alliance mariogrows secured the alpha flag' (later occurrence at t=116)", "medium", "rapidocr_objective_feed"),
        ("redeclipse", 71, "damage", "player", "bottom-left health HUD (RapidOCR HUD crop) drops 79->70 (-9) at t=71", "medium", "rapidocr_hud_crop"),
        ("redeclipse", 72, "damage", "player", "bottom-left health HUD drops 70->61 (-9) at t=72", "medium", "rapidocr_hud_crop"),
        # Xonotic / OpenArena smaller but visible HUD drops/rises
        ("xonotic", 65, "damage", "player", "bottom-left health HUD drops 29->21 (-8) between 1 s samples", "medium", "analyst_hud_sheet"),
        ("xonotic", 99, "damage", "player", "bottom-left health HUD drops 100->91 (-9) at t=99", "medium", "analyst_hud_sheet"),
        ("xonotic", 167, "heal", "player", "bottom-left health HUD rises 107->116 (+9) at t=167", "medium", "analyst_hud_sheet"),
        ("openarena", 36, "damage", "player", "bottom-center health HUD drops 33->25 (-8) at t=36", "medium", "analyst_hud_sheet"),
        ("openarena", 61, "damage", "player", "bottom-center health HUD drops 104->96 (-8) at t=61", "medium", "analyst_hud_sheet"),
        # SuperTux level completion transitions (coarse 2 s sheets; igloo/exit reached then map/loading screen)
        ("supertux", 104, "victory", "player", "reaches igloo/exit sign at t=102-104 then map/loading transition at t=106-108 (0.5 fps contact sheet)", "medium", "analyst_sheet"),
        ("supertux", 186, "victory", "player", "reaches igloo/exit at t=184-186 then map/loading transition at t=188-190", "medium", "analyst_sheet"),
        ("supertux", 464, "victory", "player", "reaches igloo/exit at t=462-464 then overworld map at t=466+", "medium", "analyst_sheet"),
        # Junk Runner 64 vehicle crash/tumble frames (0.5 fps sheets)
        ("junk_runner_64", 202, "damage", "player", "bike crashes/tumbles (airborne, blue crash sprite) at t=202 on 0.5 fps sheet", "medium", "analyst_sheet"),
        ("junk_runner_64", 220, "damage", "player", "bike crashes/tumbles at t=220", "medium", "analyst_sheet"),
        ("junk_runner_64", 240, "damage", "player", "bike crashes/tumbles at t=240", "medium", "analyst_sheet"),
        ("junk_runner_64", 282, "damage", "player", "bike crashes/tumbles at t=282", "medium", "analyst_sheet"),
        ("junk_runner_64", 324, "damage", "player", "bike crashes/tumbles at t=324", "medium", "analyst_sheet"),
        ("junk_runner_64", 330, "damage", "player", "bike crashes/tumbles at t=330", "medium", "analyst_sheet"),
    ]
    for key, t, ty, subj, ev, conf, src in extra2:
        info = meta_by_key[key]; sp = split_for(key)
        if any(e["video_key"] == key and abs(e["t_s"] - t) < 0.01 for e in events):
            # avoid exact same-time duplicate annotations
            continue
        events.append({"video_key": key, "game": info["game"], "genre": info["genre"], "coarse_group": info.get("coarse_group", info["genre"]), "split": sp,
                       "t_s": float(t), "event_type": ty, "subject": subj, "evidence": ev, "evidence_source": src, "confidence": conf, "time_precision_s": 1.0})
    # assign IDs and sort
    events.sort(key=lambda e: (e["video_key"], e["t_s"], e["event_type"]))
    for i, e in enumerate(events):
        e["event_id"] = f"{e['video_key']}_{int(round(e['t_s']*10)):05d}_{e['event_type']}_{i:04d}"
        e["label_important"] = True  # all 10 semantic event types are important categories (damage/heal/warning etc. included)
    # Negative windows: sample event-free timestamps per video from 5..85 s (within 90s corpus window; videos shorter use duration)
    rng = np.random.RandomState(20251220)
    negatives = []
    for k in keys:
        info = meta_by_key[k]; sp = split_for(k)
        dur = max(10, int(min(90, float(info.get("duration_s") or 90))))
        ev_times = [e["t_s"] for e in events if e["video_key"] == k]
        cands = [t for t in range(5, max(6, dur - 4), 3) if all(abs(t - et) > 5 for et in ev_times)]
        rng.shuffle(cands)
        take = cands[:max(2, min(8, len(cands) // 2 + 1))] if cands else []
        for t in sorted(take):
            negatives.append({"video_key": k, "game": info["game"], "genre": info["genre"], "coarse_group": info.get("coarse_group", info["genre"]), "split": sp,
                              "t_s": float(t), "event_type": "none", "label_important": False, "subject": "none",
                              "evidence": "event-free by annotation schedule (no annotated semantic event within +/-5 s); analyst/OCR screening, not full human negative GT",
                              "evidence_source": "annotation_schedule_negative", "confidence": "medium", "time_precision_s": 1.0})
    for i, n in enumerate(negatives): n["window_id"] = f"neg_{n['video_key']}_{int(n['t_s']):03d}_{i:04d}"
    # stats
    from collections import Counter
    ev_counts = Counter(e["event_type"] for e in events); sp_counts = Counter(e["split"] for e in events)
    game_counts = Counter(e["game"] for e in events)
    subject_counts = Counter(e["subject"] for e in events)
    feed_n = sum(1 for e in events if e["evidence_source"] == "rapidocr_kill_feed")
    stats = {"schema": "engawa-stage10_5-semantic-dataset-stats-v1", "n_events": len(events), "n_negative_windows": len(negatives),
             "n_videos_with_events": len({e["video_key"] for e in events}), "by_event_type": dict(sorted(ev_counts.items())), "by_split": dict(sp_counts),
             "by_game": dict(sorted(game_counts.items())), "by_subject": dict(subject_counts), "n_rapidocr_kill_feed_events": feed_n,
             "n_events_excluding_feed": len(events) - feed_n,
             "annotation_type": "analyst/OCR-assisted frame-inspection annotations with timestamps + visible evidence; NOT crowd/expert human GT; NOT teacher VLM labels",
             "split_rule": {"train_titles": S.TRAIN_TITLES, "heldout_test_titles": S.TEST_TITLES, "heldout_unseen_extra_titles": S.EXTRA_TITLES, "unit": "game title"},
             "sources": {"analyst_hud_sheet": "manual reading of enlarged 1 fps HUD-strip sheets generated from raw video", "rapidocr_kill_feed": "top-left kill-feed lines parsed from RapidOCR 1 fps timeline (visible on screen; subject=feed_reported, medium confidence)",
                          "winocr_phase1_keyword": "Phase 1 winocr OCR keyword hits verified for event overlays"},
             "caveats": ["No real game-API state logs were available for these recordings; on-screen HUD/overlays are the evidence.",
                         "Kill-feed entries may refer to other players/entities (subject=feed_reported), not necessarily the camera player.",
                         "Timestamps have ~1 s precision from 1 fps review; labels are not human-annotated GT and may contain OCR/manual errors.",
                         "Some required event types (e.g., defeat/retry/comeback) are rare or absent in specific titles; see by_event_type."]}
    doc = {"schema": "engawa-stage10_5-semantic-events-v1", "created": time.strftime("%Y-%m-%d %H:%M:%S"),
           "annotation_type": stats["annotation_type"], "events": events, "negatives": negatives, "stats": stats,
           "evidence_thumbnails": "fixtures/semantic_evidence.npz (event_id -> JPEG at event time, max width 480)"}
    (S.INPUTS / "semantic_events.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    (S.RES / "semantic_dataset_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=1))
    # evidence thumbnails for events (avoid duplicate extraction at same video/time)
    # NOTE: extraction is done separately by make_evidence_thumbs.py to keep this script fast/rerunnable.


if __name__ == "__main__":
    main()
